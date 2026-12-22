/**
 * RAM-only Active Quote Context Store (`web/src/state/activeQuoteContextStore.ts`).
 *
 * Holds active case UUID, revision label, and preemption epoch purely in memory (`@preact/signals`)
 * so navigation across Enquiries -> Quotes -> Release Gate stays synchronized and wipes cleanly on sign-out.
 */

import { signal } from "@preact/signals";

export interface ActiveQuoteContextSnapshot {
  readonly quoteCaseUuid: string | null;
  readonly revisionLabel: string;
  readonly externalCaseRef: string | null;
  readonly preemptionEpoch: number;
}

const INITIAL_CONTEXT: ActiveQuoteContextSnapshot = {
  quoteCaseUuid: null,
  revisionLabel: "R0",
  externalCaseRef: null,
  preemptionEpoch: 1,
};

export const activeQuoteContextSignal = signal<ActiveQuoteContextSnapshot>(INITIAL_CONTEXT);

export function setActiveQuoteContext(next: {
  readonly quoteCaseUuid: string | null;
  readonly revisionLabel?: string;
  readonly externalCaseRef?: string | null;
  readonly preemptionEpoch?: number;
}): void {
  const prev = activeQuoteContextSignal.value;
  activeQuoteContextSignal.value = {
    quoteCaseUuid: next.quoteCaseUuid,
    revisionLabel: next.revisionLabel ?? prev.revisionLabel ?? "R0",
    externalCaseRef: next.externalCaseRef !== undefined ? next.externalCaseRef : prev.externalCaseRef,
    preemptionEpoch: next.preemptionEpoch ?? prev.preemptionEpoch ?? 1,
  };
}

export function clearActiveQuoteContextStore(): void {
  activeQuoteContextSignal.value = INITIAL_CONTEXT;
}

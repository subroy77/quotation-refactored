/**
 * SupplyOccRebaseBanner.tsx — Single-Attempt Optimistic Concurrency Conflict Banner (`N09` / `S-06`).
 *
 * Pure Preact view leaf (`bw03`): ZERO `api/` imports, ZERO automatic retry loops (`max_attempts == 1`).
 */
import type { OccRebaseConflictSnapshot } from "../../../types/api";

export interface SupplyOccRebaseBannerProps {
  readonly conflict: OccRebaseConflictSnapshot | null;
  readonly isReloading?: boolean;
  readonly onReloadSnapshot: () => void;
  readonly onDismiss: () => void;
}

export function evaluateSupplyEpochOccConflict(
  error: unknown,
  sourceLabel = "Supply Studio Mutation"
): OccRebaseConflictSnapshot | null {
  if (typeof error !== "object" || error === null) {
    return null;
  }
  const errObj = error as {
    status?: unknown;
    detail?: unknown;
    message?: unknown;
    detailPayload?: unknown;
  };
  const status = typeof errObj.status === "number" ? errObj.status : 0;
  const payload =
    typeof errObj.detailPayload === "object" && errObj.detailPayload !== null
      ? (errObj.detailPayload as Record<string, unknown>)
      : null;
  const nestedDetail =
    payload && typeof payload.detail === "object" && payload.detail !== null
      ? (payload.detail as Record<string, unknown>)
      : payload;

  const rawCode =
    (nestedDetail && typeof nestedDetail.error_code === "string" ? nestedDetail.error_code : null) ??
    (nestedDetail && typeof nestedDetail.code === "string" ? nestedDetail.code : null) ??
    "";
  const detailText =
    (typeof errObj.detail === "string" ? errObj.detail : null) ??
    (typeof errObj.message === "string" ? errObj.message : "");

  const isOcc =
    status === 409 ||
    rawCode.includes("OCC") ||
    rawCode.includes("EPOCH_CONFLICT") ||
    rawCode.includes("STALE") ||
    detailText.includes("OCC_CONFLICT") ||
    detailText.includes("STALE_FAMILY_EPOCH") ||
    detailText.includes("EPOCH_CONFLICT");

  if (!isOcc) {
    return null;
  }

  const expectedEpochRaw =
    nestedDetail?.expected_family_epoch ?? nestedDetail?.expected_epoch_seq ?? null;
  const observedEpochRaw =
    nestedDetail?.observed_family_epoch ?? nestedDetail?.observed_epoch_seq ?? null;
  const familyCode =
    nestedDetail && typeof nestedDetail.family_code === "string"
      ? nestedDetail.family_code
      : null;
  const serverSnapshot =
    nestedDetail &&
    typeof nestedDetail.server_snapshot === "object" &&
    nestedDetail.server_snapshot !== null
      ? (nestedDetail.server_snapshot as Record<string, unknown>)
      : null;

  return {
    sourceLabel,
    familyCode,
    expectedEpoch: typeof expectedEpochRaw === "number" ? expectedEpochRaw : null,
    observedEpoch: typeof observedEpochRaw === "number" ? observedEpochRaw : null,
    message:
      detailText ||
      "Another steward committed a newer Supply epoch while this draft was open (max_attempts = 1).",
    serverSnapshot,
  };
}

export function SupplyOccRebaseBanner(props: SupplyOccRebaseBannerProps) {
  const { conflict, isReloading = false, onReloadSnapshot, onDismiss } = props;
  if (!conflict) {
    return null;
  }

  return (
    <section
      class="glassbox-alert-banner glassbox-alert-warning"
      role="alert"
      data-testid="supply-occ-rebase-banner"
    >
      <div class="glassbox-alert-header">
        <strong>
          Optimistic Concurrency Rebase Required ({conflict.sourceLabel})
        </strong>
        <span class="glassbox-badge-muted" data-testid="supply-occ-attempts-badge">
          max_attempts: 1 (no silent retry)
        </span>
      </div>
      <p class="glassbox-alert-body">
        {conflict.message}
        {conflict.familyCode ? ` · Family: ${conflict.familyCode}` : ""}
        {conflict.expectedEpoch !== null && conflict.observedEpoch !== null
          ? ` · Expected epoch ${conflict.expectedEpoch}, server at epoch ${conflict.observedEpoch}`
          : ""}
      </p>
      {conflict.serverSnapshot && (
        <details class="glassbox-inline-details">
          <summary>Inspect authoritative server snapshot</summary>
          <pre class="glassbox-json-pre">
            {JSON.stringify(conflict.serverSnapshot, null, 2)}
          </pre>
        </details>
      )}
      <div class="glassbox-alert-actions">
        <button
          type="button"
          class="btn-primary btn-sm"
          disabled={isReloading}
          onClick={onReloadSnapshot}
          data-testid="supply-occ-reload-snapshot-btn"
        >
          {isReloading ? "Reloading Server Snapshot..." : "Reload Authoritative Snapshot"}
        </button>
        <button
          type="button"
          class="btn-secondary btn-sm"
          onClick={onDismiss}
          data-testid="supply-occ-dismiss-btn"
        >
          Keep Reviewing Current Draft
        </button>
      </div>
    </section>
  );
}

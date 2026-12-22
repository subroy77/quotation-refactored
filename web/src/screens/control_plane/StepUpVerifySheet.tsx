/**
 * Props-Pure Contextual `<= 900s` Step-Up Identity Verification Sheet & Status Pill
 * (`web/src/screens/control_plane/StepUpVerifySheet.tsx` — `FR-02 § 3` & `FR-04 CLAIM-FR04-02`).
 *
 * Replaces redundant `"Refresh <=900s Step-Up"` buttons with:
 * 1. An amber `Step-Up Needed (>15m)` status pill when `auth_age_seconds > 900`.
 * 2. A contextual **"Verify Identity to Continue"** Apple HIG confirmation sheet opened
 *    automatically whenever an operator clicks a high-privilege action with stale auth age.
 *
 * Strictly props-pure (zero network client imports, zero direct HTTP calls, zero Web Storage, zero raw HTML).
 */

import { LockIcon } from "../../components/AppleIcons";

export interface StepUpStatusPillProps {
  readonly authAgeSeconds: number | null | undefined;
  readonly onRequestVerify: () => void;
}

export function formatAuthAgeHuman(authAgeSeconds: number | null | undefined): string {
  if (typeof authAgeSeconds !== "number" || !Number.isFinite(authAgeSeconds) || authAgeSeconds < 0) {
    return "Unknown";
  }
  const totalSec = Math.trunc(authAgeSeconds);
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  if (mins >= 60) {
    const hours = Math.floor(mins / 60);
    const remMins = mins % 60;
    return `${hours}h ${remMins}m`;
  }
  return `${mins}m ${secs}s`;
}

export function StepUpStatusPill(props: StepUpStatusPillProps) {
  const { authAgeSeconds, onRequestVerify } = props;
  if (typeof authAgeSeconds !== "number" || authAgeSeconds <= 900) {
    return null;
  }

  return (
    <button
      type="button"
      data-testid="step-up-needed-pill"
      class="ap-pill-btn ap-tabular"
      onClick={onRequestVerify}
      style={{
        background: "#FEF3C7",
        border: "1px solid #F59E0B",
        color: "#92400E",
        fontWeight: 600,
        padding: "5px 11px",
      }}
      title={`Last sign-in was ${formatAuthAgeHuman(authAgeSeconds)} ago. Click to verify identity.`}
    >
      <span class="ap-dot ap-dot-amber" />
      <span>Step-Up Needed (&gt;15m)</span>
    </button>
  );
}

export interface StepUpVerifySheetProps {
  readonly open: boolean;
  readonly authAgeSeconds: number | null | undefined;
  readonly pendingActionLabel: string | null;
  readonly busy?: boolean;
  readonly onConfirmVerify: () => void;
  readonly onCancel: () => void;
}

export function StepUpVerifySheet(props: StepUpVerifySheetProps) {
  const {
    open,
    authAgeSeconds,
    pendingActionLabel,
    busy = false,
    onConfirmVerify,
    onCancel,
  } = props;

  if (!open) {
    return null;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Verify Identity to Continue"
      class="ap-sheet-backdrop"
      data-testid="step-up-verify-sheet"
      onClick={onCancel}
      style={{ zIndex: 96 }}
    >
      <div
        class="ap-confirm-sheet"
        onClick={(e) => e.stopPropagation()}
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "16px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <span
            style={{
              width: "36px",
              height: "36px",
              borderRadius: "10px",
              background: "#FEF3C7",
              color: "#B45309",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              flexShrink: 0,
            }}
          >
            <LockIcon size={16} />
          </span>
          <div>
            <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600, color: "#1D1D1F" }}>
              Verify Identity to Continue
            </h2>
            <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Last verified {formatAuthAgeHuman(authAgeSeconds)} ago · 15-minute security window required
            </div>
          </div>
        </div>

        <p style={{ margin: 0, fontSize: "13px", color: "#424245", lineHeight: 1.5 }}>
          {pendingActionLabel === "Search Corporate Directory" ? (
            <>
              Refreshing your corporate sign-in restores secure read-only access to the Microsoft 365 directory for
              this browser tab.
            </>
          ) : pendingActionLabel ? (
            <>
              <strong>{pendingActionLabel}</strong> carries legal or financial accountability and requires a fresh
              corporate sign-in within the last 15 minutes before writing a signed cryptographic audit receipt.
            </>
          ) : (
            <>
              High-accountability governance, access, and budget changes require a fresh corporate sign-in within
              the last 15 minutes before writing a signed cryptographic audit receipt.
            </>
          )}
        </p>

        <div
          style={{
            display: "flex",
            justifyContent: "flex-end",
            alignItems: "center",
            gap: "8px",
            paddingTop: "6px",
          }}
        >
          <button
            type="button"
            class="ap-btn ap-btn-ghost"
            disabled={busy}
            onClick={onCancel}
          >
            Cancel
          </button>
          <button
            type="button"
            data-testid="confirm-step-up-verify-btn"
            class="ap-btn ap-btn-primary"
            disabled={busy}
            onClick={onConfirmVerify}
          >
            {busy ? "Redirecting to Microsoft…" : "Verify Identity to Continue"}
          </button>
        </div>
      </div>
    </div>
  );
}

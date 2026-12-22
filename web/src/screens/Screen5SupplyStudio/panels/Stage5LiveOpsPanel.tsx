/**
 * Stage 5 Live Ops, Evolution, Warm-Ring Rollback & Incident Controls (`FR-09F`).
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 */

import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { AlertIcon, LockIcon } from "../../../components/AppleIcons";
import type {
  EmergencyHotfixForkReceiptDto,
  OverlayRebaseReceiptViewDto,
} from "../../../types/api";
import { findSupplyWall1CurrencyViolation } from "../../../types/supplyPureGuards";

export interface Stage5LiveOpsPanelProps {
  readonly hasActiveEpoch: boolean;
  readonly activeEpochCode: string | null;
  readonly canStewardOperate: boolean;
  readonly canSafetyApprove: boolean;
  readonly isStepUpStale: boolean;
  readonly compiledFamilyCodes: readonly string[];
  readonly loadingGuild: boolean;
  readonly warmRingContent: ComponentChildren;
  readonly dialectEvolutionContent: ComponentChildren;
  readonly rebaseReceipts: readonly { case: string; verdict: string; requires_safety_approver: boolean }[];
  readonly rebaseReceiptsList?: readonly OverlayRebaseReceiptViewDto[];
  readonly lastHotfixReceipt: EmergencyHotfixForkReceiptDto | null;
  readonly onGoToStage4: () => void;
  readonly onTriggerStepUpReauth: () => void;
  readonly onEmergencyHotfixFork: (params: { familyCode: string; divisor: string }) => Promise<void>;
  readonly onEmergencySafetyBrake: (params: { rationale: string }) => Promise<void>;
  readonly onOpenControlPlaneOps: () => void;
  readonly onBackfillGuildE2: () => Promise<void>;
  readonly onRunOverlayRebaseDrill: () => Promise<void>;
}

export function Stage5LiveOpsPanel(props: Stage5LiveOpsPanelProps) {
  const {
    hasActiveEpoch,
    activeEpochCode,
    canStewardOperate,
    canSafetyApprove,
    isStepUpStale,
    compiledFamilyCodes,
    loadingGuild,
    warmRingContent,
    dialectEvolutionContent,
    rebaseReceipts,
    rebaseReceiptsList = [],
    lastHotfixReceipt,
    onGoToStage4,
    onTriggerStepUpReauth,
    onEmergencyHotfixFork,
    onEmergencySafetyBrake,
    onOpenControlPlaneOps,
    onBackfillGuildE2,
    onRunOverlayRebaseDrill,
  } = props;

  const [hotfixFamily, setHotfixFamily] = useState(compiledFamilyCodes[0] ?? "");
  const [hotfixDivisor, setHotfixDivisor] = useState("2.0");
  const [confirmHotfixOpen, setConfirmHotfixOpen] = useState(false);
  const [hotfixBusy, setHotfixBusy] = useState(false);

  const [confirmBrakeOpen, setConfirmBrakeOpen] = useState(false);
  const [brakeRationale, setBrakeRationale] = useState("");
  const [brakeBusy, setBrakeBusy] = useState(false);

  if (!hasActiveEpoch) {
    return (
      <section class="ap-card" style={{ padding: "28px 24px", textAlign: "center" }} data-testid="stage5-locked-pre-e0">
        <div style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontSize: "16px", fontWeight: 600, color: "#1D1D1F", marginBottom: "8px" }}>
          <LockIcon size={16} />
          <span>Stage 5 · Live Ops &amp; Evolution Locked</span>
        </div>
        <p style={{ margin: "0 auto 14px auto", maxWidth: "520px", fontSize: "13px", color: "#6E6E73" }}>
          Unlocks after baseline Epoch E0 is sealed. Warm-ring rollback, emergency hotfix fork, dialect evolution, and incident controls stay disabled until a live catalog baseline exists.
        </p>
        <div style={{ display: "flex", justifyContent: "center", gap: "10px", flexWrap: "wrap" }}>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onGoToStage4}>
            Go to Stage 4 (Verify &amp; Seal E0)
          </button>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onOpenControlPlaneOps}>
            Open Control Plane → Operations
          </button>
        </div>
      </section>
    );
  }

  const resolvedHotfixFamily = hotfixFamily || compiledFamilyCodes[0] || "";
  const brakeWall1Violation = findSupplyWall1CurrencyViolation(brakeRationale);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="stage5-live-ops-panel">
      {/* 1. Live Production Safeguards */}
      <section class="ap-card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "14px" }} data-testid="stage5-production-safeguards">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>
              1 · Live Production Safeguards ({activeEpochCode})
            </h2>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Instant N=3 warm-ring rollback, modal-confirmed emergency safety hotfix fork, and Lane-3 compilation brake.
            </div>
          </div>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="stage5-open-control-plane-btn" onClick={onOpenControlPlaneOps}>
            Control Plane → Operations Audit
          </button>
        </div>

        {warmRingContent}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "12px" }}>
          {/* Modal-Confirmed Emergency Safety Hotfix Fork */}
          <div style={{ padding: "14px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid #FECACA", display: "flex", flexDirection: "column", gap: "8px" }}>
            <strong style={{ fontSize: "13.5px", color: "#991B1B" }}>Emergency Safety Hotfix Fork (&lt; 1 s Mode B1)</strong>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
              {compiledFamilyCodes.length > 0 ? (
                <select class="ap-select" aria-label="Hotfix family code" value={resolvedHotfixFamily} onChange={(e) => setHotfixFamily((e.currentTarget as HTMLSelectElement).value)} style={{ fontSize: "12px" }}>
                  {compiledFamilyCodes.map((fc) => <option key={fc} value={fc}>{fc}</option>)}
                </select>
              ) : (
                <input type="text" class="ap-input" placeholder="Family code" value={hotfixFamily} onInput={(e) => setHotfixFamily((e.currentTarget as HTMLInputElement).value)} style={{ width: "120px", fontSize: "12px" }} />
              )}
              <input type="text" class="ap-input" placeholder="Divisor" value={hotfixDivisor} onInput={(e) => setHotfixDivisor((e.currentTarget as HTMLInputElement).value)} style={{ width: "86px", fontFamily: "var(--ap-mono)", fontSize: "12px" }} />
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="emergency-safety-hotfix-btn"
                style={{ background: "#B91C1C", borderColor: "#B91C1C" }}
                disabled={!canStewardOperate || !canSafetyApprove || hotfixBusy || !resolvedHotfixFamily.trim() || !hotfixDivisor.trim()}
                onClick={() => (isStepUpStale ? onTriggerStepUpReauth() : setConfirmHotfixOpen(true))}
              >
                {isStepUpStale ? "Sign In & Fork Hotfix" : "Emergency Safety Hotfix Fork"}
              </button>
            </div>
            {lastHotfixReceipt && (
              <div style={{ fontSize: "11.5px", color: "#15803D" }}>
                Hotfix Sealed: <code>{lastHotfixReceipt.hotfix_epoch_code}</code> ({lastHotfixReceipt.completed_in_ms} ms)
              </div>
            )}
          </div>

          {/* Modal-Confirmed Emergency Safety Brake (Lane 3) */}
          <div style={{ padding: "14px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid #FECACA", display: "flex", flexDirection: "column", gap: "8px" }}>
            <strong style={{ fontSize: "13.5px", color: "#991B1B" }}>Emergency Safety Brake (Lane 3 · Safety Approver)</strong>
            <div style={{ fontSize: "12px", color: "#7F1D1D" }}>
              Halts automated downstream epoch advancement immediately until cleared by Safety governance. Requires confirmation &amp; rationale.
            </div>
            <div>
              <button
                type="button"
                class="ap-btn ap-btn-danger ap-btn-sm"
                data-testid="open-emergency-safety-brake-modal-btn"
                disabled={!canSafetyApprove || brakeBusy}
                onClick={() => (isStepUpStale ? onTriggerStepUpReauth() : setConfirmBrakeOpen(true))}
              >
                {isStepUpStale ? "Sign In to Arm Safety Brake" : "🛑 Emergency Safety Brake (Lane 3)"}
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Customer Phrasing & Dialect Evolution */}
      <section style={{ display: "flex", flexDirection: "column", gap: "8px" }} data-testid="stage5-dialect-evolution">
        {dialectEvolutionContent}
      </section>

      {/* 3. Advanced / Maintenance (Collapsible) */}
      <details class="ap-card" style={{ padding: "16px 20px" }} data-testid="stage5-advanced-maintenance">
        <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "14px", color: "#1D1D1F" }}>
          3 · Advanced / Maintenance (Zero-OCR Epoch E2 Backfill &amp; 5-Case Directional Overlay Rebase Drill)
        </summary>
        <div style={{ marginTop: "12px", display: "flex", flexDirection: "column", gap: "12px" }}>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" data-testid="stage5-guild-backfill-e2-btn" disabled={!canStewardOperate || loadingGuild} onClick={() => void onBackfillGuildE2()}>
              {loadingGuild ? "Running Guild Backfill…" : "Backfill Guild Into Build (Epoch E2 · ₹0 OCR)"}
            </button>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="stage5-overlay-rebase-drill-btn" disabled={!canStewardOperate} onClick={() => void onRunOverlayRebaseDrill()}>
              Run 5-Case Overlay Rebase Drill
            </button>
          </div>

          {rebaseReceipts.length > 0 && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "8px" }}>
              {rebaseReceipts.map((r) => (
                <div key={r.case} style={{ padding: "10px", borderRadius: "8px", background: r.requires_safety_approver ? "#FEF2F2" : "#F5F5F7", fontSize: "11.5px" }}>
                  <div style={{ fontWeight: 600 }}>{r.case}</div>
                  <div style={{ color: r.requires_safety_approver ? "#B91C1C" : "#15803D" }}>{r.verdict}</div>
                </div>
              ))}
            </div>
          )}

          {rebaseReceiptsList.length > 0 && (
            <div style={{ fontSize: "12px", color: "#424245" }}>
              Rebase Build Receipts: {rebaseReceiptsList.map((r) => `${r.family_code}:${r.verdict}`).join(" · ")}
            </div>
          )}
        </div>
      </details>

      {/* Mandatory Confirmation Modal: Emergency Safety Hotfix Fork */}
      {confirmHotfixOpen && (
        <div role="dialog" aria-modal="true" aria-label="Confirm Emergency Safety Hotfix Fork" class="ap-sheet-backdrop" data-testid="confirm-hotfix-modal" style={{ zIndex: 95 }} onClick={() => setConfirmHotfixOpen(false)}>
          <div class="ap-card" style={{ maxWidth: "460px", padding: "20px", background: "#FFFFFF", display: "flex", flexDirection: "column", gap: "12px" }} onClick={(e) => e.stopPropagation()}>
            <h3 style={{ margin: 0, fontSize: "16px", color: "#B91C1C" }}>Confirm Emergency Safety Hotfix Fork</h3>
            <p style={{ margin: 0, fontSize: "13px", color: "#424245" }}>
              Forking live baseline for <strong>{resolvedHotfixFamily}</strong> with MAWP divisor <code>{hotfixDivisor}</code> using Mode B1 symbolic guardrails (&lt; 1 s).
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setConfirmHotfixOpen(false)}>Cancel</button>
              <button
                type="button"
                class="ap-btn ap-btn-danger ap-btn-sm"
                data-testid="confirm-hotfix-execute-btn"
                disabled={hotfixBusy}
                onClick={() => {
                  setHotfixBusy(true);
                  void onEmergencyHotfixFork({ familyCode: resolvedHotfixFamily, divisor: hotfixDivisor.trim() || "2.0" })
                    .finally(() => {
                      setHotfixBusy(false);
                      setConfirmHotfixOpen(false);
                    });
                }}
              >
                {hotfixBusy ? "Forking…" : "Confirm Hotfix Fork"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Mandatory Confirmation Modal: Emergency Safety Brake (Lane 3) */}
      {confirmBrakeOpen && (
        <div role="dialog" aria-modal="true" aria-label="Confirm Emergency Safety Brake" class="ap-sheet-backdrop" data-testid="confirm-safety-brake-modal" style={{ zIndex: 95 }} onClick={() => setConfirmBrakeOpen(false)}>
          <div class="ap-card" style={{ maxWidth: "480px", padding: "20px", background: "#FFFFFF", display: "flex", flexDirection: "column", gap: "12px" }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", color: "#B91C1C", fontWeight: 700, fontSize: "15.5px" }}>
              <AlertIcon size={16} />
              <span>Engage Lane-3 Emergency Safety Brake?</span>
            </div>
            <p style={{ margin: 0, fontSize: "12.5px", color: "#424245" }}>
              Provide a mandatory Wall-1 clean engineering safety rationale for the WORM governance log.
            </p>
            <input
              type="text"
              class="ap-input"
              data-testid="safety-brake-rationale-input"
              placeholder="Mandatory engineering rationale (e.g., valve flange pressure anomaly)…"
              value={brakeRationale}
              onInput={(e) => setBrakeRationale((e.currentTarget as HTMLInputElement).value)}
            />
            {brakeWall1Violation && <div role="alert" style={{ fontSize: "12px", color: "#B91C1C" }}>{brakeWall1Violation}</div>}
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setConfirmBrakeOpen(false)}>Cancel</button>
              <button
                type="button"
                class="ap-btn ap-btn-danger ap-btn-sm"
                data-testid="confirm-safety-brake-execute-btn"
                disabled={brakeBusy || brakeRationale.trim().length < 5 || Boolean(brakeWall1Violation)}
                onClick={() => {
                  setBrakeBusy(true);
                  void onEmergencySafetyBrake({ rationale: brakeRationale.trim() })
                    .finally(() => {
                      setBrakeBusy(false);
                      setConfirmBrakeOpen(false);
                    });
                }}
              >
                {brakeBusy ? "Engaging…" : "Confirm Safety Brake"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

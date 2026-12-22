/**
 * CrossSliceJoinLifecyclePanel.tsx — Stage 2 Cross-Family Join Builder & 2-Touch Revoke (`FR-09C-02`).
 * Pure Preact panel (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import type { CrossSliceJoinDryRunResultDto } from "../../../types/api";
import { findSupplyWall1CurrencyViolation } from "../../../types/supplyPureGuards";

export interface CrossSliceJoinEdgeSummary {
  readonly join_id: string;
  readonly host_family_code: string;
  readonly target_family_code: string;
  readonly status: string;
  readonly link_mode?: string;
  readonly physics_boundary_kind?: string;
}

export interface CompiledFamilyAnchorHint {
  readonly familyCode: string;
  readonly anchorId: string;
  readonly premiseSha256: string;
}

export interface CrossSliceJoinLifecyclePanelProps {
  readonly defaultHostFamilyCode: string;
  readonly compiledFamilyOptions?: readonly CompiledFamilyAnchorHint[];
  readonly hostAnchorHint?: CompiledFamilyAnchorHint | null;
  readonly existingJoins?: readonly CrossSliceJoinEdgeSummary[];
  readonly dryRunResult: CrossSliceJoinDryRunResultDto | null;
  readonly canStewardCurate?: boolean;
  readonly canSafetyApprove?: boolean;
  readonly isBusy?: boolean;
  readonly errorMessage?: string | null;
  readonly onDryRunJoin: (params: { hostFamilyCode: string; targetFamilyCode: string; linkMode: string; mountSlotLexorank: string }) => void;
  readonly onProposeJoin: (params: {
    hostFamilyCode: string;
    targetFamilyCode: string;
    linkMode?: string;
    hostAnchorId: string;
    targetAnchorId: string;
    hostPremiseBboxSha256: string;
    targetPremiseBboxSha256: string;
    rationale: string;
  }) => void;
  readonly onConfirmJoin?: (hostFamilyCode: string, targetFamilyCode: string, linkMode: string) => void;
  readonly onRevokeJoin: (params: { joinId: string; reasonCode: string; rationale: string }) => void;
  readonly onExecuteRevokeJoin?: (params: { joinId: string; reasonCode: string; rationale: string }) => void;
  readonly onStartStepUpReauth?: () => void;
  readonly onInspectDualJoinProof?: (joinId: string) => void;
}

const PHYSICS_BOUNDARY_LABELS: Record<string, string> = {
  NON_WETTED_CLAMP_ON: "Non-Wetted Clamp-On",
  ISOLATED_CLAMP_ON: "Non-Wetted Clamp-On",
  WETTED_BARRIER_SHIELD: "Wetted Barrier Shield",
  THERMOWELL_BARRIER_SHIELD: "Wetted Barrier Shield",
  Z1_ACID_MAWP_SHIELD: "Wetted Barrier Shield",
  SAFE_AREA_CONTROL_ROOM: "Safe-Area Control Room",
  SAFE_AREA_REMOTE: "Safe-Area Control Room",
  SHARED_WETTED_PROCESS: "Shared Wetted Process",
  COUPLED_WETTED_PROCESS: "Shared Wetted Process",
};

function formatPhysicsBoundary(raw?: string): string {
  return raw ? PHYSICS_BOUNDARY_LABELS[raw.toUpperCase()] ?? raw.replace(/_/g, " ") : "Shared Wetted Process";
}

function formatLinkMode(mode?: string): string {
  if (mode === "G1_INLINE_SUBGRAMMAR_GRAFT") return "Inline Option Graft (G1)";
  if (mode === "G2_COUPLED_SYSTEM_JOIN") return "Coupled System Join (G2)";
  return mode ?? "Coupled System Join (G2)";
}

export function CrossSliceJoinLifecyclePanel(props: CrossSliceJoinLifecyclePanelProps) {
  const {
    defaultHostFamilyCode,
    compiledFamilyOptions = [],
    hostAnchorHint = null,
    existingJoins = [],
    dryRunResult,
    canStewardCurate = true,
    canSafetyApprove = false,
    isBusy = false,
    errorMessage = null,
    onDryRunJoin,
    onProposeJoin,
    onConfirmJoin,
    onRevokeJoin,
    onExecuteRevokeJoin,
    onStartStepUpReauth,
    onInspectDualJoinProof,
  } = props;

  const targetChoices = compiledFamilyOptions.filter(
    (opt) => opt.familyCode.toUpperCase() !== defaultHostFamilyCode.toUpperCase()
  );
  const [targetFamilyCode, setTargetFamilyCode] = useState(targetChoices[0]?.familyCode ?? "");
  const [linkMode, setLinkMode] = useState("G2_COUPLED_SYSTEM_JOIN");
  const [mountSlotLexorank, setMountSlotLexorank] = useState("0050.A");
  const [rationale, setRationale] = useState("");

  useEffect(() => {
    if (!targetChoices.some((c) => c.familyCode === targetFamilyCode)) {
      setTargetFamilyCode(targetChoices[0]?.familyCode ?? "");
    }
  }, [defaultHostFamilyCode, targetChoices.length]);

  const selectedTargetHint = targetChoices.find((c) => c.familyCode === targetFamilyCode) ?? null;
  const resolvedHostAnchorId = hostAnchorHint?.anchorId || `${defaultHostFamilyCode}_PRIMARY_ANCHOR`;
  const resolvedTargetAnchorId = selectedTargetHint?.anchorId || `${targetFamilyCode || "TARGET"}_PRIMARY_ANCHOR`;
  const resolvedHostSha = hostAnchorHint?.premiseSha256 || "";
  const resolvedTargetSha = selectedTargetHint?.premiseSha256 || "";
  const wall1Violation = findSupplyWall1CurrencyViolation(rationale);
  const dryRunPassed = Boolean(dryRunResult?.admissible ?? dryRunResult?.passed);
  const dryRunReasons = dryRunResult?.blocking_reasons ?? [];

  return (
    <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="cross-slice-join-lifecycle-panel">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px", flexWrap: "wrap", marginBottom: "12px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "15px", fontWeight: 600 }}>Cross-Family Physical Joins (G1 Sub-Grammar &amp; G2 System Coupling)</h3>
          <p style={{ margin: "3px 0 0 0", fontSize: "12px", color: "#6E6E73" }}>
            Verify pressure/temperature barrier compatibility and provenance locks before attaching or revoking a companion family.
          </p>
        </div>
        {onStartStepUpReauth && (
          <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" onClick={onStartStepUpReauth} data-testid="join-stepup-reauth-btn">
            Refresh Sign-In Approval
          </button>
        )}
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "10px" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span>Host Family (Locked)</span>
            <input type="text" class="ap-input" value={defaultHostFamilyCode} disabled data-testid="join-host-family-locked" />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span>Target Companion Family</span>
            <select class="ap-select" data-testid="join-target-family-select" value={targetFamilyCode} disabled={targetChoices.length === 0} onChange={(e) => setTargetFamilyCode((e.currentTarget as HTMLSelectElement).value)}>
              {targetChoices.length === 0 ? <option value="">Compile a 2nd family to link</option> : targetChoices.map((opt) => <option key={opt.familyCode} value={opt.familyCode}>{opt.familyCode}</option>)}
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span>Join Coupling Mode</span>
            <select class="ap-select" data-testid="join-link-mode-select" value={linkMode} onChange={(e) => setLinkMode((e.currentTarget as HTMLSelectElement).value)}>
              <option value="G2_COUPLED_SYSTEM_JOIN">Coupled System Join (G2)</option>
              <option value="G1_INLINE_SUBGRAMMAR_GRAFT">Inline Option Graft (G1)</option>
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span>Mount Slot Order</span>
            <input type="text" class="ap-input" value={mountSlotLexorank} onInput={(e) => setMountSlotLexorank((e.currentTarget as HTMLInputElement).value)} />
          </label>
        </div>

        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
          <span>Engineering Compatibility Premise (No currency/pricing terms)</span>
          <input type="text" class="ap-input" value={rationale} onInput={(e) => setRationale((e.currentTarget as HTMLInputElement).value)} placeholder="Describe flange, thread, or barrier isolation boundary premise" />
        </label>

        {wall1Violation && <div role="alert" style={{ padding: "8px 10px", borderRadius: "8px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12px" }}>{wall1Violation}</div>}

        <details style={{ fontSize: "11.5px", color: "#6E6E73" }}>
          <summary style={{ cursor: "pointer" }}>Auto-Resolved Provenance Anchors &amp; SHA-256 Lock</summary>
          <div style={{ marginTop: "6px", fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
            Host: {resolvedHostAnchorId} ({resolvedHostSha ? resolvedHostSha.slice(0, 14) : "pending"}…) · Target: {resolvedTargetAnchorId} ({resolvedTargetSha ? resolvedTargetSha.slice(0, 14) : "pending"}…)
          </div>
        </details>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            class="ap-btn ap-btn-secondary ap-btn-sm"
            disabled={isBusy || !defaultHostFamilyCode || !targetFamilyCode}
            onClick={() => onDryRunJoin({ hostFamilyCode: defaultHostFamilyCode, targetFamilyCode, linkMode, mountSlotLexorank: mountSlotLexorank.trim() })}
            data-testid="join-dry-run-btn"
          >
            Dry-Run Join (&lt;50ms)
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            disabled={!canStewardCurate || isBusy || Boolean(wall1Violation) || !defaultHostFamilyCode || !targetFamilyCode}
            onClick={() =>
              onProposeJoin({
                hostFamilyCode: defaultHostFamilyCode,
                targetFamilyCode,
                linkMode,
                hostAnchorId: resolvedHostAnchorId,
                targetAnchorId: resolvedTargetAnchorId,
                hostPremiseBboxSha256: resolvedHostSha,
                targetPremiseBboxSha256: resolvedTargetSha,
                rationale: rationale.trim() || `Physical compatibility join ${defaultHostFamilyCode} -> ${targetFamilyCode}.`,
              })
            }
            data-testid="join-propose-btn"
          >
            Propose Cross-Family Join
          </button>
        </div>
      </div>

      {dryRunResult && (
        <div data-testid="join-dry-run-result" style={{ marginTop: "12px", padding: "10px 12px", borderRadius: "8px", background: dryRunPassed ? "#E8F8EE" : "#FEF2F2", color: dryRunPassed ? "#15803D" : "#B91C1C", fontSize: "12px" }}>
          <div><strong>Dry-Run Verdict:</strong> {dryRunPassed ? "ADMISSIBLE" : "BLOCKED"}{typeof dryRunResult.latency_ms === "number" ? ` (${dryRunResult.latency_ms} ms)` : ""}</div>
          {dryRunReasons.length > 0 && <div>Reasons: {dryRunReasons.join("; ")}</div>}
        </div>
      )}

      {errorMessage && <div role="alert" style={{ marginTop: "8px", padding: "8px 10px", borderRadius: "8px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12px" }}>{errorMessage}</div>}

      {existingJoins.length > 0 && (
        <div style={{ marginTop: "14px", paddingTop: "12px", borderTop: "1px solid rgba(0,0,0,0.06)" }}>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginBottom: "8px" }}>Active &amp; Candidate Companion Joins ({existingJoins.length})</div>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {existingJoins.map((edge) => (
              <div key={edge.join_id} style={{ padding: "10px 12px", borderRadius: "10px", background: "#FBFBFD", border: "1px solid rgba(0,0,0,0.07)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", fontSize: "12px" }}>
                <div>
                  <strong>{edge.host_family_code} → {edge.target_family_code}</strong> · {formatLinkMode(edge.link_mode)} · <span>{formatPhysicsBoundary(edge.physics_boundary_kind)}</span> ·{" "}
                  <strong style={{ color: edge.status === "CONFIRMED_ACTIVE" ? "#15803D" : "#B45309" }}>{edge.status}</strong>
                </div>
                <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                  {onInspectDualJoinProof && <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => onInspectDualJoinProof(edge.join_id)}>Inspect Dual BBox Proof</button>}
                  {onConfirmJoin && canStewardCurate && edge.status !== "CONFIRMED_ACTIVE" && (
                    <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" onClick={() => onConfirmJoin(edge.host_family_code, edge.target_family_code, edge.link_mode ?? "G2_COUPLED_SYSTEM_JOIN")}>
                      Confirm Join
                    </button>
                  )}
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    style={{ color: "#B91C1C" }}
                    disabled={isBusy || Boolean(wall1Violation)}
                    onClick={() => onRevokeJoin({ joinId: edge.join_id, reasonCode: "PHYSICAL_INCOMPATIBILITY", rationale: rationale.trim() || "Propose revocation under 2-Touch safety audit." })}
                    data-testid={`join-revoke-${edge.join_id}`}
                  >
                    Propose Revoke (2-Touch)
                  </button>
                  {onExecuteRevokeJoin && canSafetyApprove && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-danger ap-btn-sm"
                      disabled={isBusy || Boolean(wall1Violation)}
                      onClick={() => onExecuteRevokeJoin({ joinId: edge.join_id, reasonCode: "PHYSICAL_INCOMPATIBILITY", rationale: rationale.trim() || "Countersigned safety revocation execution." })}
                      data-testid={`join-execute-revoke-${edge.join_id}`}
                    >
                      Execute Revoke
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

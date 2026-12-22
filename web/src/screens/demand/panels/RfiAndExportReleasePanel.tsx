/**
 * Leaf Panel #5 — Proposal Release Gate, WORM Export Downloads, Mode A1 Replay & Stage S10 PO Gate
 * (`web/src/screens/demand/panels/RfiAndExportReleasePanel.tsx`, `<= 380` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Hosts canonical `data-testid="wall1-scope-badge"` (`D-06 § 4.3` & `§ 4.4`).
 */

import { useState } from "preact/hooks";
import type {
  ExportArtifactKind,
  LifecycleStage,
  OfflineReplayVerificationReportDto,
  PoReconciliationHyperedgeResultDto,
} from "../../../types/demandGlassbox";
import { WALL1_TECHNICAL_OFFER_SCOPE_BADGE_TEXT } from "../../../types/demandGlassbox";

export interface RfiAuthorityPinView {
  readonly pin_id: string;
  readonly pin_kind: string;
  readonly pin_status: string;
  readonly target_spec_group_id?: string | null;
  readonly rationale_text: string;
  readonly proposer_oid: string;
  readonly proposer_display_name: string;
  readonly premise_constraint_hash: string;
}

export interface RfiAndExportReleasePanelProps {
  readonly quoteCaseUuid: string;
  readonly revisionLabel: string;
  readonly lifecycleStage: LifecycleStage;
  readonly committedWalLsn: string;
  readonly replayReport: OfflineReplayVerificationReportDto | null;
  readonly poResult: PoReconciliationHyperedgeResultDto | null;
  readonly authorityPins?: readonly RfiAuthorityPinView[];
  readonly currentPremiseHash?: string | null;
  readonly groupPremiseHashes?: ReadonlyArray<readonly [string, string]>;
  readonly currentActorOid?: string | null;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly busy: boolean;
  readonly onRequestStepUpReauth: () => void;
  readonly onIssueFrozenQuote: () => void;
  readonly onProposeAuthorityPin?: (params: {
    readonly pinKind:
      | "SAFETY_WAIVER_PIN"
      | "STATUTORY_DEVIATION_PIN"
      | "SENIOR_TECHNICAL_REVIEW_PIN"
      | "COMMERCIAL_HOLD_PIN";
    readonly rationaleText: string;
    readonly targetSpecGroupId?: string | null;
  }) => void;
  readonly onCountersignAuthorityPin?: (pinId: string, expectedPremiseHash: string) => void;
  readonly onRejectAuthorityPin?: (pinId: string, reason: string) => void;
  readonly onDownloadExport: (artifactKind: ExportArtifactKind) => void;
  readonly onTriggerOfflineReplay: () => void;
  readonly onSubmitPoReconciliation: (poReferenceNo: string, artifactIds: readonly string[]) => void;
}

const EXPORT_BUTTONS: ReadonlyArray<{ readonly kind: ExportArtifactKind; readonly label: string }> = [
  { kind: "OFFER_PDF", label: "Offer PDF" },
  { kind: "OFFER_DOCX", label: "Offer DOCX" },
  { kind: "SCHEDULE_XLSX", label: "ISA-20 Schedule XLSX" },
  { kind: "TURNAROUND_XLSX", label: "Buyer Turnaround XLSX" },
  { kind: "TURNAROUND_CSV", label: "Buyer Turnaround CSV" },
  { kind: "RFI_PACK_PDF", label: "RFI Pack PDF" },
  { kind: "RFI_PACK_DOCX", label: "RFI Pack DOCX" },
  { kind: "RFI_PACK_XLSX", label: "RFI Pack XLSX" },
];

export function RfiAndExportReleasePanel(props: RfiAndExportReleasePanelProps) {
  const {
    quoteCaseUuid,
    revisionLabel,
    lifecycleStage,
    committedWalLsn,
    replayReport,
    poResult,
    authorityPins = [],
    currentPremiseHash = null,
    groupPremiseHashes = [],
    currentActorOid = null,
    stepUpAuthAgeSeconds,
    busy,
    onRequestStepUpReauth,
    onIssueFrozenQuote,
    onProposeAuthorityPin,
    onCountersignAuthorityPin,
    onRejectAuthorityPin,
    onDownloadExport,
    onTriggerOfflineReplay,
    onSubmitPoReconciliation,
  } = props;

  const [pinKind, setPinKind] = useState<
    | "SAFETY_WAIVER_PIN"
    | "STATUTORY_DEVIATION_PIN"
    | "SENIOR_TECHNICAL_REVIEW_PIN"
    | "COMMERCIAL_HOLD_PIN"
  >("SAFETY_WAIVER_PIN");
  const [pinRationale, setPinRationale] = useState<string>("");
  const [targetSpecGroupId, setTargetSpecGroupId] = useState<string>("");
  const [poReferenceNo, setPoReferenceNo] = useState<string>("");
  const [poArtifactIdsCsv, setPoArtifactIdsCsv] = useState<string>("");

  const stepUpFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 900;
  const isFrozenIssued =
    lifecycleStage === "S8_FROZEN_PROPOSAL_ISSUED" ||
    lifecycleStage === "S10_CLOSED_WON_PO_RECONCILED";
  const hasPendingSafetyOrStatutoryPin = authorityPins.some(
    (p) =>
      p.pin_status === "PENDING_PEER_COUNTERSIGN" &&
      (p.pin_kind === "SAFETY_WAIVER_PIN" ||
        p.pin_kind === "STATUTORY_DEVIATION_PIN" ||
        p.pin_kind === "SENIOR_TECHNICAL_REVIEW_PIN")
  );
  const canResolvePremiseHash = Boolean(
    (targetSpecGroupId && groupPremiseHashes.some(([gid]) => gid === targetSpecGroupId)) ||
      (currentPremiseHash && /^[0-9a-f]{64}$/i.test(currentPremiseHash))
  );

  return (
    <section
      class="ap-card"
      data-testid="rfi-and-export-release-panel"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "14px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "10px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
            Proposal Release Gate, WORM Exports &amp; Offline Replay
          </h3>
          <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px" }}>
            Case <code>{quoteCaseUuid.slice(0, 8)}…</code> · Rev <code>{revisionLabel}</code> · Stage{" "}
            <code>{lifecycleStage}</code> · Causal Fence <code>LSN {committedWalLsn}</code>
          </div>
        </div>
        <span
          data-testid="wall1-scope-badge"
          style={{
            padding: "4px 10px",
            borderRadius: "999px",
            background: "#EBF5FF",
            border: "1px solid #BFDBFE",
            color: "#1E3A8A",
            fontSize: "11.5px",
            fontWeight: 600,
          }}
        >
          {WALL1_TECHNICAL_OFFER_SCOPE_BADGE_TEXT}
        </span>
      </div>

      {/* Step-Up Entra Auth & S7 -> S8 Frozen Issuance */}
      <div
        style={{
          padding: "12px 14px",
          borderRadius: "10px",
          background: "#F5F5F7",
          display: "flex",
          flexDirection: "column",
          gap: "10px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <div style={{ fontSize: "12.5px", color: "#1D1D1F" }}>
            <strong>Stage S7 → S8 Frozen Proposal Seal (Step-Up &le; 900s):</strong>{" "}
            <span style={{ color: stepUpFresh ? "#15803D" : "#B45309", fontWeight: 600 }}>
              {stepUpFresh
                ? `Step-Up Fresh (${stepUpAuthAgeSeconds}s)`
                : "Fresh Microsoft Entra Step-Up Re-Auth Required"}
            </span>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              disabled={busy}
              onClick={onRequestStepUpReauth}
            >
              Refresh Step-Up Auth
            </button>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              disabled={busy || isFrozenIssued || hasPendingSafetyOrStatutoryPin}
              onClick={() => onIssueFrozenQuote()}
            >
              {isFrozenIssued
                ? "Frozen Proposal Issued"
                : hasPendingSafetyOrStatutoryPin
                  ? "Awaiting 2-Touch Peer Countersign"
                  : busy
                    ? "Sealing…"
                    : "Issue Frozen Technical Proposal"}
            </button>
          </div>
        </div>
        {hasPendingSafetyOrStatutoryPin && !isFrozenIssued && (
          <div style={{ fontSize: "11.5px", color: "#B45309", fontWeight: 600 }}>
            Awaiting distinct peer countersign on pending 2-Touch authority pin(s) before frozen issuance.
          </div>
        )}

        {/* Native 2-Touch Safety / Statutory Authority Pins (Zero JWT Paste Boxes) */}
        <div
          data-testid="rfi-native-two-touch-pins"
          style={{
            padding: "10px 12px",
            borderRadius: "8px",
            background: "#FFFFFF",
            border: "1px solid rgba(0,0,0,0.08)",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          <div style={{ fontSize: "12px", fontWeight: 600, color: "#1D1D1F" }}>
            Native 2-Touch Approval Pins ({authorityPins.length})
          </div>
          {authorityPins.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "12px" }}>
              {authorityPins.map((pin) => {
                const isSelf = Boolean(currentActorOid && pin.proposer_oid === currentActorOid);
                const isPending = pin.pin_status === "PENDING_PEER_COUNTERSIGN";
                return (
                  <div
                    key={pin.pin_id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: "8px",
                      padding: "6px 8px",
                      borderRadius: "6px",
                      background: "#F5F5F7",
                    }}
                  >
                    <div>
                      <strong>{pin.pin_kind}</strong> · <code>{pin.pin_status}</code> · Proposed by{" "}
                      {pin.proposer_display_name}
                      <div style={{ fontSize: "11px", color: "#6E6E73" }}>{pin.rationale_text}</div>
                    </div>
                    {isPending && (
                      <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                        {isSelf ? (
                          <span style={{ fontSize: "11px", color: "#B45309", fontWeight: 600 }}>
                            Awaiting Peer Countersign
                          </span>
                        ) : (
                          <>
                            {onCountersignAuthorityPin && (
                              <button
                                type="button"
                                class="ap-btn ap-btn-primary ap-btn-sm"
                                disabled={busy || !stepUpFresh}
                                onClick={() =>
                                  onCountersignAuthorityPin(pin.pin_id, pin.premise_constraint_hash)
                                }
                              >
                                Peer Countersign
                              </button>
                            )}
                            {onRejectAuthorityPin && (
                              <button
                                type="button"
                                class="ap-btn ap-btn-ghost ap-btn-sm"
                                disabled={busy}
                                onClick={() =>
                                  onRejectAuthorityPin(pin.pin_id, "Returned by peer reviewer")
                                }
                              >
                                Reject
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {onProposeAuthorityPin && !isFrozenIssued && (
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
              <select
                aria-label="Authority pin kind"
                class="ap-select"
                value={pinKind}
                disabled={busy}
                onChange={(e) =>
                  setPinKind(
                    (e.target as HTMLSelectElement).value as
                      | "SAFETY_WAIVER_PIN"
                      | "STATUTORY_DEVIATION_PIN"
                      | "SENIOR_TECHNICAL_REVIEW_PIN"
                      | "COMMERCIAL_HOLD_PIN"
                  )
                }
                style={{ fontSize: "12px" }}
              >
                <option value="SAFETY_WAIVER_PIN">SAFETY_WAIVER_PIN</option>
                <option value="STATUTORY_DEVIATION_PIN">STATUTORY_DEVIATION_PIN</option>
                <option value="SENIOR_TECHNICAL_REVIEW_PIN">SENIOR_TECHNICAL_REVIEW_PIN</option>
                <option value="COMMERCIAL_HOLD_PIN">COMMERCIAL_HOLD_PIN</option>
              </select>
              {groupPremiseHashes.length > 0 && (
                <select
                  aria-label="Target spec group"
                  class="ap-select"
                  value={targetSpecGroupId}
                  disabled={busy}
                  onChange={(e) => setTargetSpecGroupId((e.target as HTMLSelectElement).value)}
                  style={{ fontSize: "12px" }}
                >
                  <option value="">Revision-Wide Scope</option>
                  {groupPremiseHashes.map(([gid]) => (
                    <option key={gid} value={gid}>
                      {gid}
                    </option>
                  ))}
                </select>
              )}
              <input
                type="text"
                class="ap-input"
                placeholder="Engineering rationale for 2-Touch peer approval (>= 5 chars)…"
                value={pinRationale}
                disabled={busy}
                onInput={(e) => setPinRationale((e.target as HTMLInputElement).value)}
                style={{ flex: "1 1 220px", fontSize: "12px" }}
              />
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={busy || pinRationale.trim().length < 5 || !canResolvePremiseHash}
                onClick={() => {
                  onProposeAuthorityPin({
                    pinKind,
                    rationaleText: pinRationale.trim(),
                    targetSpecGroupId: targetSpecGroupId || null,
                  });
                  setPinRationale("");
                }}
              >
                Propose 2-Touch Pin
              </button>
            </div>
          )}
        </div>
      </div>

      {/* GZip-Bypassed WORM Export Downloads */}
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
        <div style={{ fontSize: "12px", fontWeight: 600, color: "#424245" }}>
          Immutable WORM Artifacts (GZip-Bypassed Binary Stream + Read-Audit Logged)
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
          {EXPORT_BUTTONS.map((btn) => (
            <button
              key={btn.kind}
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              disabled={busy}
              onClick={() => onDownloadExport(btn.kind)}
            >
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      {/* Mode A1 Offline Replay Verification */}
      <div
        style={{
          padding: "12px 14px",
          borderRadius: "10px",
          border: "1px solid var(--ap-border)",
          display: "flex",
          flexDirection: "column",
          gap: "8px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          <strong style={{ fontSize: "13px" }}>Mode A1 10-Tuple Offline Replay Audit (&lt; 35 ms, 0 RPC)</strong>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            disabled={busy}
            onClick={onTriggerOfflineReplay}
          >
            Verify Offline Replay
          </button>
        </div>
        {replayReport && (
          <div
            style={{
              padding: "9px 11px",
              borderRadius: "8px",
              background:
                replayReport.signature_valid &&
                replayReport.worm_chain_valid &&
                replayReport.deterministic_cpu_replay_exact
                  ? "#E8F8EE"
                  : "#FEF2F2",
              fontSize: "12px",
              color: "#1D1D1F",
            }}
          >
            Snapshot <code>{replayReport.snapshot_id.slice(0, 12)}…</code> · {replayReport.elapsed_ms_int} ms ·
            Sig: <strong>{String(replayReport.signature_valid)}</strong> · WORM Chain:{" "}
            <strong>{String(replayReport.worm_chain_valid)}</strong> · CPU Exact:{" "}
            <strong>{String(replayReport.deterministic_cpu_replay_exact)}</strong> · Legal Compliance:{" "}
            <strong>{String(replayReport.legal_compliance_as_of_issuance)}</strong>
            {replayReport.post_commit_revoke_notices.length > 0 && (
              <div style={{ marginTop: "6px", color: "#B45309", fontWeight: 600 }}>
                Post-Commit Recall Notices: {replayReport.post_commit_revoke_notices.map((n) => n.advisory_summary).join(" | ")}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Stage S10 PO Reconciliation */}
      <div
        style={{
          padding: "12px 14px",
          borderRadius: "10px",
          border: "1px solid var(--ap-border)",
          display: "flex",
          flexDirection: "column",
          gap: "8px",
        }}
      >
        <strong style={{ fontSize: "13px" }}>Stage S10 Closed-Won PO Technical Reconciliation</strong>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          <input
            type="text"
            class="ap-input"
            placeholder="Buyer PO Reference No."
            value={poReferenceNo}
            disabled={busy}
            onInput={(e) => setPoReferenceNo((e.target as HTMLInputElement).value)}
            style={{ width: "200px", fontSize: "12px" }}
          />
          <input
            type="text"
            class="ap-input"
            placeholder="PO Artifact UUIDs (comma-separated)"
            value={poArtifactIdsCsv}
            disabled={busy}
            onInput={(e) => setPoArtifactIdsCsv((e.target as HTMLInputElement).value)}
            style={{ flex: "1 1 240px", fontSize: "12px" }}
          />
          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            disabled={busy || !poReferenceNo.trim()}
            onClick={() => {
              const ids = poArtifactIdsCsv
                .split(",")
                .map((s) => s.trim())
                .filter((s) => s.length > 0);
              onSubmitPoReconciliation(poReferenceNo.trim(), ids);
            }}
          >
            Reconcile Won PO
          </button>
        </div>
        {poResult && (
          <div style={{ fontSize: "12px", color: "#424245" }}>
            Verdict: <strong>{poResult.verdict}</strong> · Severability:{" "}
            <code>{poResult.commercial_severability_mode}</code> · P1:{String(poResult.p1_technical_containment_passed)}{" "}
            P2:{String(poResult.p2_waiver_survival_passed)} P3:{String(poResult.p3_gtc_and_zero_holds_passed)}{" "}
            P4:{String(poResult.p4_physical_lot_conservation_passed)}
            {poResult.mismatch_details.length > 0 && (
              <div style={{ color: "#B91C1C", marginTop: "4px" }}>
                Mismatches: {poResult.mismatch_details.join(" · ")}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

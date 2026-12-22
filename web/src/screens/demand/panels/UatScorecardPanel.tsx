/**
 * Leaf Panel #6 — Airlocked UAT Constructive Crucible & Aggregate Scorecard Panel
 * (`web/src/screens/demand/panels/UatScorecardPanel.tsx`, `<= 320` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Wall 5 Airlock: displays strictly aggregate scalar scores — ZERO blind-holdout case IDs or text!
 */

import { useState } from "preact/hooks";
import type {
  DemandUatAggregateScorecardDto,
  DemandUatEvaluationRequestDto,
  DemandUatRunScope,
} from "../../../types/demandGlassbox";

export interface UatScorecardPanelProps {
  readonly requests: readonly DemandUatEvaluationRequestDto[];
  readonly scorecards: readonly DemandUatAggregateScorecardDto[];
  readonly stepUpAuthAgeSeconds: number | null;
  readonly busy: boolean;
  readonly onRequestStepUpReauth: () => void;
  readonly onEnqueueUatRun: (
    runScope: DemandUatRunScope,
    cartridgeEpochSha256: string,
    calibrationMapSha256: string,
    overlayBundleSha256: string
  ) => void;
}

export function UatScorecardPanel(props: UatScorecardPanelProps) {
  const {
    requests,
    scorecards,
    stepUpAuthAgeSeconds,
    busy,
    onRequestStepUpReauth,
    onEnqueueUatRun,
  } = props;

  const [runScope, setRunScope] = useState<DemandUatRunScope>("DEV_55_DRY_RUN");
  const [cartridgeSha, setCartridgeSha] = useState<string>("");
  const [calibrationSha, setCalibrationSha] = useState<string>("");
  const [overlayBundleSha, setOverlayBundleSha] = useState<string>("");

  const stepUpFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 900;

  return (
    <section
      class="ap-card"
      data-testid="screen3-uat-crucible-card"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "14px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
            Constructive Crucible Airlock (DEV_55 ⊥ Blind Holdout Release Gate)
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Wall 5 Airlock: Holdout runs dispatch to isolated <code>canaryEvalJob</code> and return aggregate scalar scorecards only.
          </div>
        </div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={onRequestStepUpReauth}
        >
          {stepUpFresh ? `Step-Up Fresh (${stepUpAuthAgeSeconds}s)` : "Refresh Step-Up (<= 900s)"}
        </button>
      </div>

      {/* Dispatch Form */}
      <div
        style={{
          padding: "12px 14px",
          borderRadius: "10px",
          background: "#F5F5F7",
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: "8px",
          alignItems: "end",
        }}
      >
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Evaluation Partition Scope</span>
          <select
            class="ap-select"
            value={runScope}
            disabled={busy}
            onChange={(e) => setRunScope((e.target as HTMLSelectElement).value as DemandUatRunScope)}
          >
            <option value="DEV_55_DRY_RUN">DEV_55 Dry Run</option>
            <option value="RELEASE_GATE_BLIND_HOLDOUT">Release Gate (Airlocked Holdout)</option>
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Cartridge Epoch SHA-256</span>
          <input
            type="text"
            class="ap-input"
            placeholder="64-hex cartridge epoch digest"
            value={cartridgeSha}
            disabled={busy}
            onInput={(e) => setCartridgeSha((e.target as HTMLInputElement).value)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Calibration Map SHA-256</span>
          <input
            type="text"
            class="ap-input"
            placeholder="64-hex PAVA map digest"
            value={calibrationSha}
            disabled={busy}
            onInput={(e) => setCalibrationSha((e.target as HTMLInputElement).value)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>DEV-55 Overlay Bundle SHA-256</span>
          <input
            type="text"
            class="ap-input"
            placeholder="64-hex overlay bundle digest"
            value={overlayBundleSha}
            disabled={busy}
            onInput={(e) => setOverlayBundleSha((e.target as HTMLInputElement).value)}
          />
        </label>
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy || !cartridgeSha.trim() || !calibrationSha.trim() || !overlayBundleSha.trim()}
          onClick={() =>
            onEnqueueUatRun(
              runScope,
              cartridgeSha.trim(),
              calibrationSha.trim(),
              overlayBundleSha.trim()
            )
          }
        >
          {busy ? "Dispatching…" : "Enqueue Airlocked UAT Run"}
        </button>
      </div>

      {/* Aggregate Scorecards */}
      {scorecards.length > 0 && (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
            <thead>
              <tr style={{ textAlign: "left", color: "#6E6E73", borderBottom: "1px solid var(--ap-border)" }}>
                <th style={{ padding: "7px 8px" }}>Scope</th>
                <th style={{ padding: "7px 8px" }}>DEV-55 3-Warrant</th>
                <th style={{ padding: "7px 8px" }}>Holdout Scalar</th>
                <th style={{ padding: "7px 8px" }}>Δ Gen / Pass@k</th>
                <th style={{ padding: "7px 8px" }}>ECE Post / PPI</th>
                <th style={{ padding: "7px 8px" }}>Gate Verdict</th>
              </tr>
            </thead>
            <tbody class="ap-tabular">
              {scorecards.map((sc) => (
                <tr key={sc.uat_run_id} style={{ borderBottom: "1px solid var(--ap-hairline)" }}>
                  <td style={{ padding: "8px" }}>
                    <strong>{sc.run_scope}</strong>
                    <div style={{ fontSize: "11px", color: "#6E6E73" }}>
                      DEV={sc.dev55_case_count} · HLD={sc.holdout_case_count}
                    </div>
                  </td>
                  <td style={{ padding: "8px" }}>
                    {(sc.dev55_weighted_3warrant_bps / 100).toFixed(2)}%
                    <div style={{ fontSize: "10.5px", color: "#6E6E73" }}>
                      E:{(sc.dev55_w_exact_bps / 100).toFixed(1)}% · C:{(sc.dev55_w_cone_bps / 100).toFixed(1)}% · A:
                      {(sc.dev55_w_abstain_bps / 100).toFixed(1)}%
                    </div>
                  </td>
                  <td style={{ padding: "8px" }}>
                    {sc.holdout_weighted_3warrant_bps !== null &&
                    sc.holdout_weighted_3warrant_bps !== undefined
                      ? `${(sc.holdout_weighted_3warrant_bps / 100).toFixed(2)}%`
                      : "N/A (Dry Run)"}
                  </td>
                  <td style={{ padding: "8px" }}>
                    {(sc.delta_gen_bps / 100).toFixed(2)}% / {(sc.pass_k_rate_bps / 100).toFixed(1)}%
                  </td>
                  <td style={{ padding: "8px" }}>
                    {(sc.calibration_ece_post_bps / 100).toFixed(2)}% / {(sc.ppi_prose_lcb95_bps / 100).toFixed(1)}%
                  </td>
                  <td style={{ padding: "8px" }}>
                    <span
                      style={{
                        padding: "2px 8px",
                        borderRadius: "999px",
                        fontSize: "11px",
                        fontWeight: 600,
                        background: sc.multiplicative_gate_passed ? "#E8F8EE" : "#FEF2F2",
                        color: sc.multiplicative_gate_passed ? "#15803D" : "#D70015",
                      }}
                    >
                      {sc.multiplicative_gate_passed ? "GATE PASSED" : "BLOCKED"}
                    </span>
                    {sc.blocking_reason_codes.length > 0 && (
                      <div style={{ fontSize: "10.5px", color: "#B91C1C", marginTop: "3px" }}>
                        {sc.blocking_reason_codes.join(", ")}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Recent Evaluation Requests */}
      {requests.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <div style={{ fontSize: "12px", fontWeight: 600, color: "#424245" }}>
            Queued / Recent Evaluation Jobs ({requests.length})
          </div>
          {requests.slice(0, 6).map((req) => (
            <div
              key={req.request_id}
              style={{
                padding: "8px 10px",
                borderRadius: "8px",
                background: "#FBFBFD",
                border: "1px solid var(--ap-border)",
                fontSize: "11.5px",
                display: "flex",
                justifyContent: "space-between",
                gap: "8px",
                flexWrap: "wrap",
              }}
            >
              <span>
                <code>{req.request_id.slice(0, 8)}…</code> · <strong>{req.run_scope}</strong>
              </span>
              <span>
                Status: <code>{req.status}</code> · {req.created_at_utc}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

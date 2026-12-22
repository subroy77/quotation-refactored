/**
 * Leaf Panel #8 — Pure-Integer PAVA Isotonic Calibration Map & Reliability Curve
 * (`web/src/screens/demand/panels/PavaCalibrationPanel.tsx`, `<= 300` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Strict Preact kebab-case SVG (`text-anchor`, `stroke-width`, `stroke-dasharray`,
 * `dominant-baseline`) + Ring-0 immutable thresholds `(9800, 9500, 8500)` bps.
 */

import { useState } from "preact/hooks";
import type { ExactBpsIsotonicCalibrationMapDto } from "../../../types/demandGlassbox";

export interface PavaCalibrationPanelProps {
  readonly calibrationMaps: readonly ExactBpsIsotonicCalibrationMapDto[];
  readonly ring0ThresholdsBps: readonly [9800, 9500, 8500];
  readonly stepUpAuthAgeSeconds: number | null;
  readonly busy: boolean;
  readonly onRequestStepUpReauth: () => void;
  readonly onTriggerPavaFit: (
    modelSlotName: string,
    modelWeightEpoch: string,
    cohortProvenanceKind:
      | "DEV_55_EXOGENOUS_GOLD"
      | "SETTLED_S10_HUMAN_VERIFIED"
      | "COMBINED_EXOGENOUS_VERIFIED"
  ) => void;
}

export function PavaCalibrationPanel(props: PavaCalibrationPanelProps) {
  const {
    calibrationMaps,
    ring0ThresholdsBps,
    stepUpAuthAgeSeconds,
    busy,
    onRequestStepUpReauth,
    onTriggerPavaFit,
  } = props;

  const [modelSlotName, setModelSlotName] = useState<string>("SLOT_2_FRONTIER_VISION_PRIMARY");
  const [modelWeightEpoch, setModelWeightEpoch] = useState<string>("2026-11-stable");
  const [provenanceKind, setProvenanceKind] = useState<
    "DEV_55_EXOGENOUS_GOLD" | "SETTLED_S10_HUMAN_VERIFIED" | "COMBINED_EXOGENOUS_VERIFIED"
  >("DEV_55_EXOGENOUS_GOLD");

  const activeMap = calibrationMaps[0] ?? null;
  const stepUpFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 900;

  // Map 0..10000 bps onto SVG viewport (x: 42..342, y: 158..18)
  const toSvgX = (bps: number): number => Math.round(42 + (Math.max(0, Math.min(10000, bps)) * 300) / 10000);
  const toSvgY = (bps: number): number => Math.round(158 - (Math.max(0, Math.min(10000, bps)) * 140) / 10000);

  const knotPolyline = activeMap
    ? activeMap.knots
        .map((k) => {
          const midRaw = Math.round((k.raw_min_bps + k.raw_max_bps) / 2);
          return `${toSvgX(midRaw)},${toSvgY(k.calibrated_bps)}`;
        })
        .join(" ")
    : "";

  return (
    <section
      class="ap-card"
      data-testid="pava-calibration-panel"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Pure-Integer PAVA Calibration Maps ({calibrationMaps.length})
          </h3>
          <div class="ap-tabular" style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
            Ring-0 Immutable Thresholds: Exact ≥ {(ring0ThresholdsBps[0] / 100).toFixed(0)}% · Cone ≥{" "}
            {(ring0ThresholdsBps[1] / 100).toFixed(0)}% · Abstain &lt; {(ring0ThresholdsBps[2] / 100).toFixed(0)}%
          </div>
        </div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={onRequestStepUpReauth}
        >
          {stepUpFresh ? `Step-Up Fresh (${stepUpAuthAgeSeconds}s)` : "Refresh Step-Up"}
        </button>
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
        <input
          type="text"
          class="ap-input"
          value={modelSlotName}
          disabled={busy}
          onInput={(e) => setModelSlotName((e.target as HTMLInputElement).value)}
          style={{ width: "220px", fontSize: "12px" }}
        />
        <input
          type="text"
          class="ap-input"
          value={modelWeightEpoch}
          disabled={busy}
          onInput={(e) => setModelWeightEpoch((e.target as HTMLInputElement).value)}
          style={{ width: "160px", fontSize: "12px" }}
        />
        <select
          aria-label="Exogenous calibration cohort provenance"
          class="ap-select"
          value={provenanceKind}
          disabled={busy}
          onChange={(e) =>
            setProvenanceKind(
              (e.target as HTMLSelectElement).value as
                | "DEV_55_EXOGENOUS_GOLD"
                | "SETTLED_S10_HUMAN_VERIFIED"
                | "COMBINED_EXOGENOUS_VERIFIED"
            )
          }
        >
          <option value="DEV_55_EXOGENOUS_GOLD">DEV_55 Exogenous Gold</option>
          <option value="SETTLED_S10_HUMAN_VERIFIED">Settled Stage-S10 Human Verified</option>
          <option value="COMBINED_EXOGENOUS_VERIFIED">Combined Exogenous Verified</option>
        </select>
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy || !modelSlotName.trim() || !modelWeightEpoch.trim()}
          onClick={() =>
            onTriggerPavaFit(modelSlotName.trim(), modelWeightEpoch.trim(), provenanceKind)
          }
        >
          {busy ? "Fitting PAVA…" : "Fit Pure-Integer PAVA Map"}
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "12px", alignItems: "center" }}>
        <svg
          width="100%"
          viewBox="0 0 380 185"
          role="img"
          aria-label="Isotonic PAVA reliability curve"
          data-testid="pava-reliability-svg"
          style={{ background: "#FBFBFD", borderRadius: "10px", border: "1px solid var(--ap-border)" }}
        >
          <line x1="42" y1="158" x2="342" y2="158" stroke="#86868B" stroke-width="1" />
          <line x1="42" y1="18" x2="42" y2="158" stroke="#86868B" stroke-width="1" />
          <line x1="42" y1="158" x2="342" y2="18" stroke="#AEAEB2" stroke-width="1" stroke-dasharray="4 3" />
          {ring0ThresholdsBps.map((thr) => (
            <line
              key={thr}
              x1="42"
              y1={toSvgY(thr)}
              x2="342"
              y2={toSvgY(thr)}
              stroke="#16A34A"
              stroke-width="1"
              stroke-dasharray="2 3"
            />
          ))}
          {knotPolyline && (
            <polyline
              fill="none"
              stroke="#0071E3"
              stroke-width="2.2"
              points={knotPolyline}
            />
          )}
          {activeMap?.knots.map((k, idx) => {
            const cx = toSvgX(Math.round((k.raw_min_bps + k.raw_max_bps) / 2));
            const cy = toSvgY(k.calibrated_bps);
            return <circle key={idx} cx={cx} cy={cy} r="3.5" fill="#0071E3" />;
          })}
          <text x="192" y="176" fill="#6E6E73" font-size="10.5" text-anchor="middle">
            Raw Confidence (0..10000 bps)
          </text>
          <text x="16" y="88" fill="#6E6E73" font-size="10" text-anchor="middle" dominant-baseline="middle">
            Cal
          </text>
        </svg>

        {activeMap ? (
          <div class="ap-tabular" style={{ fontSize: "12px", display: "flex", flexDirection: "column", gap: "6px" }}>
            <div>
              <strong>{activeMap.model_slot_name}</strong> ({activeMap.model_weight_epoch})
            </div>
            <div>
              Provenance: <code>{activeMap.cohort_provenance_kind}</code> · Samples: <strong>{activeMap.sample_count}</strong>
            </div>
            <div>
              ECE: {(activeMap.ece_pre_bps / 100).toFixed(2)}% → <strong>{(activeMap.ece_post_bps / 100).toFixed(2)}%</strong> · Brier:{" "}
              {(activeMap.brier_pre_bps / 100).toFixed(2)}% → <strong>{(activeMap.brier_post_bps / 100).toFixed(2)}%</strong>
            </div>
            <div>
              Gate:{" "}
              <strong style={{ color: activeMap.calibration_gate_passed ? "#15803D" : "#D70015" }}>
                {activeMap.calibration_gate_passed ? "PASSED" : "BLOCKED"}
              </strong>{" "}
              · Map SHA: <code>{activeMap.calibration_map_sha256.slice(0, 14)}…</code>
            </div>
          </div>
        ) : (
          <div style={{ fontSize: "12px", color: "#6E6E73" }}>
            No calibration map fitted yet. Trigger a pure-integer PAVA fit over exogenous DEV-55 or settled S10 gold records.
          </div>
        )}
      </div>
    </section>
  );
}

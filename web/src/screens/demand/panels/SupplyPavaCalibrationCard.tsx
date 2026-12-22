/**
 * SupplyPavaCalibrationCard.tsx — Supply PAVA Confidence Calibration Reliability Card (`N11`/`N12`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports.
 * Handles both `knots` (`raw_min_bps`/`raw_max_bps`/`calibrated_bps`/`svg_x_px`/`svg_y_px`) and
 * legacy `points`, reads `ring0_thresholds_bps` (`9800 / 9500 / 8500`), and renders a calm Day-1
 * empty state when `active_map === null` (closes `LIVE-BUG-01`).
 */
import { useMemo, useState } from "preact/hooks";
import type { PavaCalibrationKnotDto, SupplyPavaCalibrationOverviewDto } from "../../../types/api";
import { findSupplyWall1CurrencyViolation } from "../../../types/supplyPureGuards";

export interface SupplyPavaCalibrationCardProps {
  readonly overview: SupplyPavaCalibrationOverviewDto | null;
  readonly isBusy?: boolean;
  readonly errorMessage?: string | null;
  readonly onRefresh?: () => void;
  readonly onFitPavaCalibration: (params: { rationale: string }) => void;
}

const PLOT_X0 = 42;
const PLOT_X1 = 342;
const PLOT_Y0 = 18;
const PLOT_Y1 = 158;

interface NormalizedReliabilityPoint {
  readonly rawBps: number;
  readonly calBps: number;
  readonly svgX: number;
  readonly svgY: number;
}

function normalizeKnotPoint(k: PavaCalibrationKnotDto): NormalizedReliabilityPoint {
  const rawBps =
    typeof k.raw_confidence_bps === "number"
      ? k.raw_confidence_bps
      : typeof k.raw_min_bps === "number" && typeof k.raw_max_bps === "number"
        ? Math.round((k.raw_min_bps + k.raw_max_bps) / 2)
        : (k.raw_max_bps ?? k.raw_min_bps ?? 0);
  const calBps =
    typeof k.calibrated_confidence_bps === "number"
      ? k.calibrated_confidence_bps
      : (k.calibrated_bps ?? 0);
  const clampedX = Math.max(0, Math.min(10000, rawBps));
  const clampedY = Math.max(0, Math.min(10000, calBps));
  const svgX =
    typeof k.svg_x_px === "number"
      ? Math.round(k.svg_x_px)
      : Math.round(PLOT_X0 + (clampedX * (PLOT_X1 - PLOT_X0)) / 10000);
  const svgY =
    typeof k.svg_y_px === "number"
      ? Math.round(k.svg_y_px)
      : Math.round(PLOT_Y1 - (clampedY * (PLOT_Y1 - PLOT_Y0)) / 10000);
  return { rawBps: clampedX, calBps: clampedY, svgX, svgY };
}

export function SupplyPavaCalibrationCard(props: SupplyPavaCalibrationCardProps) {
  const {
    overview,
    isBusy = false,
    errorMessage = null,
    onRefresh,
    onFitPavaCalibration,
  } = props;

  const [fitRationale, setFitRationale] = useState("");
  const wall1Violation = findSupplyWall1CurrencyViolation(fitRationale);
  const activeMap = overview?.active_map ?? null;

  const thresholds = activeMap?.ring0_thresholds_bps ?? overview?.ring0_thresholds_bps ?? [9800, 9500, 8500];
  const autoCommitBps = activeMap?.auto_commit_threshold_bps ?? thresholds[0] ?? 9800;
  const softReviewBps = activeMap?.soft_review_threshold_bps ?? thresholds[1] ?? 9500;
  const abstainBps = activeMap?.abstain_threshold_bps ?? thresholds[2] ?? 8500;
  const verifiedSamples = overview?.verified_sample_count ?? activeMap?.sample_count ?? 0;
  const requiredSamples = overview?.required_sample_count ?? 30;

  const polylinePoints = useMemo(() => {
    const rawKnots: readonly PavaCalibrationKnotDto[] =
      (activeMap?.knots && activeMap.knots.length > 0
        ? activeMap.knots
        : activeMap?.points && activeMap.points.length > 0
          ? activeMap.points
          : overview?.knots ?? []);
    if (rawKnots.length === 0) {
      return "";
    }
    const normalized = rawKnots.map(normalizeKnotPoint).sort((a, b) => a.rawBps - b.rawBps);
    return normalized.map((pt) => `${pt.svgX},${pt.svgY}`).join(" ");
  }, [activeMap, overview]);

  return (
    <section class="glassbox-card" data-testid="supply-pava-calibration-card">
      <div class="glassbox-card-header">
        <div>
          <h4>PAVA Monotone Confidence Calibration (N11 / N12)</h4>
          <p class="glassbox-muted">
            Isotonic reliability mapping ({autoCommitBps} / {softReviewBps} / {abstainBps} bps Ring-0 bands; target ECE_post &le; 200 bps).
          </p>
        </div>
        {onRefresh && (
          <button
            type="button"
            class="btn-secondary btn-sm"
            disabled={isBusy}
            onClick={onRefresh}
            data-testid="pava-refresh-btn"
          >
            Refresh PAVA
          </button>
        )}
      </div>

      {errorMessage && (
        <div class="glassbox-inline-error" role="alert">
          {errorMessage}
        </div>
      )}

      {activeMap ? (
        <div class="glassbox-pava-body">
          <div class="glassbox-metrics-strip">
            <span>ECE Pre: {activeMap.ece_pre_bps} bps</span>
            <span
              class={activeMap.ece_post_bps <= 200 ? "glassbox-badge-ok" : "glassbox-badge-danger"}
              data-testid="pava-ece-post-badge"
            >
              ECE Post: {activeMap.ece_post_bps} bps
            </span>
            <span>Auto-Commit: {autoCommitBps} bps</span>
            <span>Soft-Review: {softReviewBps} bps</span>
            <span>Abstain: {abstainBps} bps</span>
          </div>

          <svg
            viewBox="0 0 360 180"
            width="360"
            height="180"
            role="img"
            aria-label="Supply PAVA calibration reliability curve"
          >
            <rect
              x={PLOT_X0}
              y={PLOT_Y0}
              width={PLOT_X1 - PLOT_X0}
              height={PLOT_Y1 - PLOT_Y0}
              fill="#f8fafc"
              stroke="#cbd5e1"
              stroke-width="1"
            />
            <line
              x1={PLOT_X0}
              y1={PLOT_Y1}
              x2={PLOT_X1}
              y2={PLOT_Y0}
              stroke="#94a3b8"
              stroke-width="1"
              stroke-dasharray="4 3"
            />
            {polylinePoints && (
              <polyline
                fill="none"
                stroke="#2563eb"
                stroke-width="2"
                points={polylinePoints}
              />
            )}
            <text x="192" y="174" text-anchor="middle" font-size="10" fill="#475569">
              Raw Model Confidence (0–10000 bps)
            </text>
            <text x="14" y="88" text-anchor="middle" font-size="10" fill="#475569" transform="rotate(-90 14 88)">
              Calibrated
            </text>
          </svg>
        </div>
      ) : (
        <div
          data-testid="pava-day1-empty-state"
          style={{
            padding: "12px 14px",
            borderRadius: "10px",
            background: "#F5F5F7",
            fontSize: "12.5px",
            color: "#424245",
          }}
        >
          <strong>Awaiting real verified samples ({verifiedSamples} / {requiredSamples})</strong>
          <div style={{ marginTop: "4px", color: "#6E6E73" }}>
            Ring-0 safety thresholds remain active ({autoCommitBps} / {softReviewBps} / {abstainBps} bps). Once{" "}
            {requiredSamples} verified ground-truth adjudications are collected, run Fit PAVA Calibration to seal a monotone curve.
          </div>
        </div>
      )}

      <div class="glassbox-form-stack">
        <label class="glassbox-field">
          <span>Re-Fit Rationale (Wall-1 clean)</span>
          <input
            type="text"
            value={fitRationale}
            onInput={(e) => setFitRationale((e.currentTarget as HTMLInputElement).value)}
            placeholder="e.g., Recalibrate after audited corpus additions"
          />
        </label>
        {wall1Violation && (
          <div class="glassbox-inline-error" role="alert">
            {wall1Violation}
          </div>
        )}
        <button
          type="button"
          class="btn-primary btn-sm"
          disabled={isBusy || Boolean(wall1Violation)}
          onClick={() =>
            onFitPavaCalibration({
              rationale: fitRationale.trim() || "Re-fit Supply PAVA calibration map.",
            })
          }
          data-testid="pava-fit-btn"
        >
          {isBusy ? "Fitting PAVA Curve..." : "Fit PAVA Calibration (N12)"}
        </button>
      </div>
    </section>
  );
}

/**
 * Leaf Panel #9 — Demand FinOps Burn & Wall-4 Integer Micro-INR Envelope Panel
 * (`web/src/screens/demand/panels/DemandFinOpsBurnPanel.tsx`, `<= 240` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Uses pure integer micro-INR arithmetic only (0 IEEE-754 float money calculations).
 */

import { useEffect, useState } from "preact/hooks";
import type { DemandFinOpsEnvelopeDto } from "../../../types/demandGlassbox";
import { formatMicroInrExact } from "../../../types/demandGlassbox";

export interface DemandFinOpsBurnPanelProps {
  readonly envelope: DemandFinOpsEnvelopeDto;
  readonly mtdDemandSettledMicroInr: number;
  readonly dailyDemandSettledMicroInr: number;
  readonly mtdShadowSettledMicroInr: number;
  readonly activeTrancheLeasedMicroInr: number;
  readonly activeTrancheCount: number;
  readonly busy: boolean;
  readonly onUpdateEnvelope: (nextEnvelope: DemandFinOpsEnvelopeDto, reasonText: string) => void;
}

const WALL4_MAX_MONTHLY_MICRO_INR = 50_000_000_000;

export function DemandFinOpsBurnPanel(props: DemandFinOpsBurnPanelProps) {
  const {
    envelope,
    mtdDemandSettledMicroInr,
    dailyDemandSettledMicroInr,
    mtdShadowSettledMicroInr,
    activeTrancheLeasedMicroInr,
    activeTrancheCount,
    busy,
    onUpdateEnvelope,
  } = props;

  const [monthlyInr, setMonthlyInr] = useState<string>(
    String(Math.trunc(envelope.monthly_demand_ceiling_micro_inr / 1_000_000))
  );
  const [dailyInr, setDailyInr] = useState<string>(
    String(Math.trunc(envelope.daily_demand_soft_cap_micro_inr / 1_000_000))
  );
  const [perQuoteInr, setPerQuoteInr] = useState<string>(
    String(Math.trunc(envelope.per_quote_hard_cap_micro_inr / 1_000_000))
  );
  const [reasonText, setReasonText] = useState<string>(
    "FINOPS_ADMIN calibrated Demand envelope under Wall 4 ceiling"
  );
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    setMonthlyInr(String(Math.trunc(envelope.monthly_demand_ceiling_micro_inr / 1_000_000)));
    setDailyInr(String(Math.trunc(envelope.daily_demand_soft_cap_micro_inr / 1_000_000)));
    setPerQuoteInr(String(Math.trunc(envelope.per_quote_hard_cap_micro_inr / 1_000_000)));
  }, [
    envelope.monthly_demand_ceiling_micro_inr,
    envelope.daily_demand_soft_cap_micro_inr,
    envelope.per_quote_hard_cap_micro_inr,
  ]);

  function applyWall4Preset(monthly: number, daily: number, perQuote: number, label: string): void {
    setMonthlyInr(String(monthly));
    setDailyInr(String(daily));
    setPerQuoteInr(String(perQuote));
    setReasonText(`Applied Wall-4 preset ${label}`);
    setValidationError(null);
  }

  function handleSave(): void {
    const monthlyMicro = Math.max(0, Math.trunc(Number(monthlyInr) || 0)) * 1_000_000;
    const dailyMicro = Math.max(0, Math.trunc(Number(dailyInr) || 0)) * 1_000_000;
    const perQuoteMicro = Math.max(0, Math.trunc(Number(perQuoteInr) || 0)) * 1_000_000;
    if (monthlyMicro <= 0 || monthlyMicro > WALL4_MAX_MONTHLY_MICRO_INR) {
      setValidationError("Monthly Demand ceiling must be between ₹1 and ₹50,000 (Wall 4 limit).");
      return;
    }
    if (reasonText.trim().length < 6) {
      setValidationError("Provide an audit reason (>= 6 characters).");
      return;
    }
    setValidationError(null);
    onUpdateEnvelope(
      {
        ...envelope,
        monthly_demand_ceiling_micro_inr: monthlyMicro,
        daily_demand_soft_cap_micro_inr: dailyMicro,
        per_quote_hard_cap_micro_inr: perQuoteMicro,
      },
      reasonText.trim()
    );
  }

  return (
    <section
      class="ap-card"
      data-testid="demand-finops-burn-panel"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
          Demand Live Quote Spend &amp; Tranche Lease Envelopes (Wall 4)
        </h3>
        <span class="ap-tabular" style={{ fontSize: "12px", color: "#15803D", fontWeight: 600 }}>
          Active Leases: {activeTrancheCount} ({formatMicroInrExact(activeTrancheLeasedMicroInr)})
        </span>
      </div>

      <div
        class="ap-tabular"
        style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "10px" }}
      >
        <div style={{ padding: "12px", borderRadius: "10px", background: "#F5F5F7" }}>
          <div style={{ fontSize: "11px", color: "#6E6E73" }}>MTD Demand Settled</div>
          <div style={{ fontSize: "16px", fontWeight: 600, color: "#0071E3", marginTop: "3px" }}>
            {formatMicroInrExact(mtdDemandSettledMicroInr)} / {formatMicroInrExact(envelope.monthly_demand_ceiling_micro_inr)}
          </div>
        </div>
        <div style={{ padding: "12px", borderRadius: "10px", background: "#F5F5F7" }}>
          <div style={{ fontSize: "11px", color: "#6E6E73" }}>Daily Demand Settled (IST)</div>
          <div style={{ fontSize: "16px", fontWeight: 600, marginTop: "3px" }}>
            {formatMicroInrExact(dailyDemandSettledMicroInr)} / {formatMicroInrExact(envelope.daily_demand_soft_cap_micro_inr)}
          </div>
        </div>
        <div style={{ padding: "12px", borderRadius: "10px", background: "#F5F5F7" }}>
          <div style={{ fontSize: "11px", color: "#6E6E73" }}>Shadow / Canary MTD</div>
          <div style={{ fontSize: "16px", fontWeight: 600, marginTop: "3px" }}>
            {formatMicroInrExact(mtdShadowSettledMicroInr)} / {formatMicroInrExact(envelope.shadow_canary_monthly_cap_micro_inr)}
          </div>
        </div>
      </div>

      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center", fontSize: "11.5px" }}>
        <span style={{ color: "#6E6E73", fontWeight: 600 }}>Wall-4 Presets:</span>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={() => applyWall4Preset(30000, 2000, 150, "Balanced 60/30/10")}
        >
          60 / 30 / 10 (₹30k)
        </button>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={() => applyWall4Preset(35000, 2500, 200, "Demand Heavy 70/25/5")}
        >
          70 / 25 / 5 (₹35k)
        </button>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={() => applyWall4Preset(27500, 1800, 150, "Catalog Build 55/35/10")}
        >
          55 / 35 / 10 (₹27.5k)
        </button>
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "flex-end" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>Monthly Cap (₹)</span>
          <input
            type="number"
            class="ap-input"
            value={monthlyInr}
            disabled={busy}
            onInput={(e) => setMonthlyInr((e.target as HTMLInputElement).value)}
            style={{ width: "110px", fontSize: "12px" }}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>Daily Soft Cap (₹)</span>
          <input
            type="number"
            class="ap-input"
            value={dailyInr}
            disabled={busy}
            onInput={(e) => setDailyInr((e.target as HTMLInputElement).value)}
            style={{ width: "110px", fontSize: "12px" }}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>Per-Quote Hard Cap (₹)</span>
          <input
            type="number"
            class="ap-input"
            value={perQuoteInr}
            disabled={busy}
            onInput={(e) => setPerQuoteInr((e.target as HTMLInputElement).value)}
            style={{ width: "110px", fontSize: "12px" }}
          />
        </label>
        <input
          type="text"
          class="ap-input"
          placeholder="Audit justification…"
          value={reasonText}
          disabled={busy}
          onInput={(e) => setReasonText((e.target as HTMLInputElement).value)}
          style={{ flex: "1 1 200px", fontSize: "12px" }}
        />
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy}
          onClick={handleSave}
        >
          Update Demand Envelope
        </button>
      </div>

      {validationError && (
        <div role="alert" style={{ fontSize: "12px", color: "#D70015", fontWeight: 600 }}>
          {validationError}
        </div>
      )}
    </section>
  );
}

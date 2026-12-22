/**
 * Leaf Panel #11 — Demand QoS WFQ Policy & Live Model-Slot Residency Bindings Panel
 * (`web/src/screens/demand/panels/DemandQosAndModelSlotsPanel.tsx`, `<= 220` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Enforces WFQ `p0 + p1 + p2 == 10000` bps and AIMD `0..4` worker limits.
 */

import { useEffect, useState } from "preact/hooks";
import type {
  DemandModelSlotBindingViewDto,
  DemandQosPolicyDto,
} from "../../../types/demandGlassbox";

export interface DemandQosAndModelSlotsPanelProps {
  readonly qosPolicy: DemandQosPolicyDto;
  readonly liveModelSlots: readonly DemandModelSlotBindingViewDto[];
  readonly busy: boolean;
  readonly onUpdateQosPolicy: (nextPolicy: DemandQosPolicyDto, reasonText: string) => void;
}

export function DemandQosAndModelSlotsPanel(props: DemandQosAndModelSlotsPanelProps) {
  const { qosPolicy, liveModelSlots, busy, onUpdateQosPolicy } = props;

  const [p0Bps, setP0Bps] = useState<string>(String(qosPolicy.p0_weight_bps ?? 6000));
  const [p1Bps, setP1Bps] = useState<string>(String(qosPolicy.p1_weight_bps ?? 3000));
  const [p2Bps, setP2Bps] = useState<string>(String(qosPolicy.p2_weight_bps ?? 1000));
  const [aimdMax, setAimdMax] = useState<string>(String(qosPolicy.aimd_max_demand_workers ?? 2));
  const [shedThreshold, setShedThreshold] = useState<string>(
    String(qosPolicy.queue_depth_shed_p2_threshold ?? 25)
  );
  const [reasonText, setReasonText] = useState<string>("Updated Demand WFQ / AIMD policy");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    setP0Bps(String(qosPolicy.p0_weight_bps ?? 6000));
    setP1Bps(String(qosPolicy.p1_weight_bps ?? 3000));
    setP2Bps(String(qosPolicy.p2_weight_bps ?? 1000));
    setAimdMax(String(qosPolicy.aimd_max_demand_workers ?? 2));
    setShedThreshold(String(qosPolicy.queue_depth_shed_p2_threshold ?? 25));
  }, [
    qosPolicy.p0_weight_bps,
    qosPolicy.p1_weight_bps,
    qosPolicy.p2_weight_bps,
    qosPolicy.aimd_max_demand_workers,
    qosPolicy.queue_depth_shed_p2_threshold,
  ]);

  function handleSave(): void {
    const p0 = Math.trunc(Number(p0Bps) || 0);
    const p1 = Math.trunc(Number(p1Bps) || 0);
    const p2 = Math.trunc(Number(p2Bps) || 0);
    const aimd = Math.trunc(Number(aimdMax) || 0);
    const shed = Math.max(1, Math.trunc(Number(shedThreshold) || 1));

    if (p0 + p1 + p2 !== 10000 || p0 < 0 || p1 < 0 || p2 < 0) {
      setValidationError(`WFQ weights must sum to exactly 10000 bps (currently ${p0 + p1 + p2} bps).`);
      return;
    }
    if (aimd < 0 || aimd > 4) {
      setValidationError("AIMD max Demand workers must be in range 0..4.");
      return;
    }
    setValidationError(null);
    onUpdateQosPolicy(
      {
        p0_weight_bps: p0,
        p1_weight_bps: p1,
        p2_weight_bps: p2,
        aimd_max_demand_workers: aimd,
        queue_depth_shed_p2_threshold: shed,
      },
      reasonText.trim() || "Updated Demand WFQ/AIMD policy"
    );
  }

  return (
    <section
      class="ap-card"
      data-testid="demand-qos-and-model-slots-panel"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div>
        <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
          Demand QoS WFQ Policy &amp; Read-Only Live Model Slots ({liveModelSlots.length})
        </h3>
        <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
          75% Demand Live Quota Bulkhead · India Regional Standard · <code>p0 + p1 + p2 = 10000 bps</code>
        </div>
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "flex-end" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>P0 Live (bps)</span>
          <input type="number" class="ap-input" value={p0Bps} disabled={busy} onInput={(e) => setP0Bps((e.target as HTMLInputElement).value)} style={{ width: "86px" }} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>P1 Batch (bps)</span>
          <input type="number" class="ap-input" value={p1Bps} disabled={busy} onInput={(e) => setP1Bps((e.target as HTMLInputElement).value)} style={{ width: "86px" }} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>P2 Shadow (bps)</span>
          <input type="number" class="ap-input" value={p2Bps} disabled={busy} onInput={(e) => setP2Bps((e.target as HTMLInputElement).value)} style={{ width: "86px" }} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>AIMD (0..4)</span>
          <input type="number" class="ap-input" value={aimdMax} disabled={busy} onInput={(e) => setAimdMax((e.target as HTMLInputElement).value)} style={{ width: "74px" }} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px" }}>
          <span style={{ color: "#6E6E73" }}>Shed P2 Depth</span>
          <input type="number" class="ap-input" value={shedThreshold} disabled={busy} onInput={(e) => setShedThreshold((e.target as HTMLInputElement).value)} style={{ width: "86px" }} />
        </label>
        <input
          type="text"
          class="ap-input"
          value={reasonText}
          disabled={busy}
          onInput={(e) => setReasonText((e.target as HTMLInputElement).value)}
          style={{ flex: "1 1 170px", fontSize: "12px" }}
        />
        <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" disabled={busy} onClick={handleSave}>
          Save QoS Policy
        </button>
      </div>

      {validationError && (
        <div role="alert" style={{ fontSize: "12px", color: "#D70015", fontWeight: 600 }}>
          {validationError}
        </div>
      )}

      {liveModelSlots.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "8px" }}>
          {liveModelSlots.map((slot) => (
            <div
              key={slot.binding_id}
              style={{
                padding: "9px 11px",
                borderRadius: "9px",
                background: "#F5F5F7",
                fontSize: "11.5px",
              }}
            >
              <div style={{ fontWeight: 600, color: "#1D1D1F" }}>{slot.logical_slot_code}</div>
              <div style={{ color: "#424245", marginTop: "2px" }}>
                {slot.deployment_name} ({slot.pinned_model_version})
              </div>
              <div class="ap-tabular" style={{ color: "#6E6E73", marginTop: "2px" }}>
                {slot.azure_region} · {slot.plane_quota_pool} · {(slot.tpm_quota_limit ?? 0).toLocaleString()} TPM
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

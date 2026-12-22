/**
 * Stage 2 CAD & Glass-Pad Geometry Simulator Sub-Panel (`FR-09C-02`).
 *
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML.
 * Dynamically bound to `selectedDetail.family_code` (zero hardcoded `"RFG"`)
 * and strictly guarded for nullable `pad_tiling` (`pad_tiling: null`).
 */

import { useState } from "preact/hooks";
import type {
  CadAndPadSimulationDto,
  CompiledFamilyExplorerDetailDto,
} from "../../../types/api";
import { familySupportsCadSimulator } from "../../../types/supplyPureGuards";

export interface CadSimulatorSubPanelProps {
  readonly familyDetail: CompiledFamilyExplorerDetailDto | null;
  readonly cadSim: CadAndPadSimulationDto | null;
  readonly simulating: boolean;
  readonly errorMessage?: string | null;
  readonly onSimulateCad: (params: {
    familyCode: string;
    ccMm: string;
    valveSlotToken: string;
    alarmSetpointsMm: string[];
  }) => void;
}

export function CadSimulatorSubPanel(props: CadSimulatorSubPanelProps) {
  const { familyDetail, cadSim, simulating, errorMessage = null, onSimulateCad } = props;

  const [ccInput, setCcInput] = useState<string>("1450");
  const [valveToken, setValveToken] = useState<string>("STD_INTEGRAL");
  const [alarmMm, setAlarmMm] = useState<string>("620");

  if (!familyDetail || !familySupportsCadSimulator(familyDetail)) {
    return (
      <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="cad-simulator-unavailable">
        <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
          CAD &amp; Pad Geometry Simulator Not Applicable
        </strong>
        <p style={{ margin: "6px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
          {familyDetail
            ? `${familyDetail.family_code} does not expose longitudinal span, pad-tiling, chamber-split, or coupled stackup parameters.`
            : "Select a compiled family with span/pad geometry to simulate physical layout."}
        </p>
      </section>
    );
  }

  const caps = familyDetail.cad_geometry_capabilities;
  const activeSim = cadSim && cadSim.family_code === familyDetail.family_code ? cadSim : null;
  const reedContinuous = activeSim
    ? activeSim.chamber_split.reed_chain_continuous ??
      activeSim.chamber_split.mgt_reed_chain_continuous ??
      true
    : true;

  return (
    <section
      class="ap-card"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
      data-testid="cad-simulator-subpanel"
    >
      <div>
        <h3 style={{ margin: 0, fontSize: "15px", fontWeight: 600 }}>
          CAD Geometry &amp; Pad-Tiling Simulator · {familyDetail.family_code}
        </h3>
        <p style={{ margin: "4px 0 0 0", fontSize: "12px", color: "#6E6E73" }}>
          Test center-to-center span, bonnet offset, and alarm positions against exact base-10 mechanical envelopes.
        </p>
      </div>

      <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "flex-end" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
          <span>Center-to-Center CC (mm)</span>
          <input
            type="number"
            class="ap-input"
            data-testid="cad-sim-cc-input"
            value={ccInput}
            onInput={(e) => setCcInput((e.target as HTMLInputElement).value)}
            style={{ width: "130px" }}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
          <span>Isolation Valve Bonnet</span>
          <select
            class="ap-select"
            data-testid="cad-sim-valve-select"
            value={valveToken}
            onChange={(e) => setValveToken((e.target as HTMLSelectElement).value)}
          >
            <option value="STD_INTEGRAL">Standard Integral Bonnet (85 mm)</option>
            <option value="IBR_HEAVY_BONNET">High-Pressure Flanged Bonnet (130 mm)</option>
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
          <span>Critical Alarm Setpoint (mm)</span>
          <input
            type="number"
            class="ap-input"
            data-testid="cad-sim-alarm-input"
            value={alarmMm}
            onInput={(e) => setAlarmMm((e.target as HTMLInputElement).value)}
            style={{ width: "130px" }}
          />
        </label>
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          data-testid="simulate-pad-tiler-btn"
          disabled={simulating}
          onClick={() =>
            onSimulateCad({
              familyCode: familyDetail.family_code,
              ccMm: ccInput,
              valveSlotToken: valveToken,
              alarmSetpointsMm: alarmMm
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
            })
          }
        >
          {simulating ? "Simulating…" : `Run ${familyDetail.family_code} CAD Check`}
        </button>
      </div>

      {errorMessage && (
        <div
          role="alert"
          style={{
            padding: "8px 12px",
            borderRadius: "8px",
            background: "#FEF2F2",
            color: "#B91C1C",
            fontSize: "12px",
          }}
        >
          {errorMessage}
        </div>
      )}

      {activeSim && (
        <div
          data-testid="cad-sim-results"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
            gap: "10px",
          }}
        >
          {caps?.has_affine_span && (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12px" }}>
              <div style={{ fontWeight: 600 }}>Visible Span</div>
              <div>
                Visibility: <strong>{activeSim.affine_span.visibility_mm} mm</strong> ·{" "}
                <strong style={{ color: activeSim.affine_span.admissible ? "#15803D" : "#B91C1C" }}>
                  {activeSim.affine_span.admissible ? "Admissible" : activeSim.affine_span.veto_code ?? "Out of bounds"}
                </strong>
              </div>
            </div>
          )}

          {activeSim.pad_tiling ? (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12px" }}>
              <div style={{ fontWeight: 600 }}>Uniform Glass-Pad Tiling</div>
              <div>
                {activeSim.pad_tiling.gauge_body_count} body × {activeSim.pad_tiling.sections_per_gauge} × Size{" "}
                {activeSim.pad_tiling.module_size_code} ({activeSim.pad_tiling.total_visible_mm} mm visible)
              </div>
              {activeSim.pad_tiling.blind_web_setpoint_collisions_mm.length > 0 && (
                <div style={{ color: "#B45309", fontWeight: 600, marginTop: "4px" }}>
                  Blind-web overlap at {activeSim.pad_tiling.blind_web_setpoint_collisions_mm.join(", ")} mm — consider
                  staggered dual-gauge.
                </div>
              )}
            </div>
          ) : (
            caps?.has_pad_tiler && (
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12px" }}>
                <div style={{ fontWeight: 600 }}>Glass-Pad Tiling</div>
                <div style={{ color: "#6E6E73" }}>No glass-pad tiling vector emitted for this configuration.</div>
              </div>
            )
          )}

          {caps?.has_chamber_split && (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12px" }}>
              <div style={{ fontWeight: 600 }}>Chamber Split &amp; Sensor Chain</div>
              <div>
                {activeSim.chamber_split.section_count} section(s) · {activeSim.chamber_split.support_brackets} bracket(s) ·
                Reed Chain: <strong>{reedContinuous ? "Continuous" : "Interrupted"}</strong>
              </div>
            </div>
          )}

          {caps?.has_coupled_stackup && (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12px" }}>
              <div style={{ fontWeight: 600 }}>Coupled Companion Stackup</div>
              <div>
                Sensor IL: <strong>{activeSim.coupled_tw_stackup.sensor_il_mm} mm</strong> · TL:{" "}
                <strong>{activeSim.coupled_tw_stackup.sensor_tl_mm} mm</strong>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

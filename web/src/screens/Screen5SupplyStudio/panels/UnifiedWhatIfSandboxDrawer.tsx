/**
 * Props-Pure Unified What-If Sandbox Drawer (`UnifiedWhatIfSandboxDrawer.tsx` — `FR-09B-01/03`).
 * Strictly props-pure (`<= 380 LOC`, `0` `api/` imports, `0` raw `fetch`, `0` Web Storage).
 */
import { useState } from "preact/hooks";
import { AlertIcon, CloseIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type {
  PreferencesStudioOverviewDto,
  PreferencesWhatIfResponseDto,
  SafetyStudioOverviewDto,
  SafetyWhatIfModeCode,
  SafetyWhatIfResponseDto,
} from "../../../types/api";

export interface UnifiedWhatIfSandboxDrawerProps {
  readonly open: boolean;
  readonly compiledFamilyCount: number;
  readonly defaultFamilyCode: string;
  readonly safetyOverview: SafetyStudioOverviewDto | null;
  readonly preferencesOverview: PreferencesStudioOverviewDto | null;
  readonly onClose: () => void;
  readonly onEvaluateSafetyWhatIf: (payload: Record<string, unknown>) => Promise<SafetyWhatIfResponseDto>;
  readonly onEvaluatePreferencesWhatIf: (payload: Record<string, unknown>) => Promise<PreferencesWhatIfResponseDto>;
}

const SAFETY_MODES: ReadonlyArray<{ id: SafetyWhatIfModeCode; label: string; needsFamily: boolean }> = [
  { id: "CORROSION", label: "2D Corrosion", needsFamily: false },
  { id: "PT_ENVELOPE", label: "P-T & 3-Zone", needsFamily: true },
  { id: "BORE_AND_FLANGE", label: "Bore & Flange (DT-04)", needsFamily: true },
  { id: "STATUTORY_COMPLIANCE", label: "Statutory (DT-05)", needsFamily: true },
];

export function UnifiedWhatIfSandboxDrawer(props: UnifiedWhatIfSandboxDrawerProps) {
  const { open, compiledFamilyCount, defaultFamilyCode, safetyOverview, preferencesOverview, onClose, onEvaluateSafetyWhatIf, onEvaluatePreferencesWhatIf } = props;

  const [activeTab, setActiveTab] = useState<"SAFETY" | "PREFERENCES">("SAFETY");
  const [safetyMode, setSafetyMode] = useState<SafetyWhatIfModeCode>("CORROSION");
  const [safetyFamily, setSafetyFamily] = useState<string>(defaultFamilyCode);
  const [wiPressureBar, setWiPressureBar] = useState<string>("6.0");
  const [wiTempC, setWiTempC] = useState<string>("40.0");
  const [wiSpecies, setWiSpecies] = useState<string>("H2SO4");
  const [wiConcPct, setWiConcPct] = useState<string>("20");
  const [wiMaterial, setWiMaterial] = useState<string>("CS");
  const [wiShield, setWiShield] = useState<string>("");
  const [wiDn, setWiDn] = useState<string>("50");
  const [wiBuyerStd, setWiBuyerStd] = useState<string>("ASME_B16_5");
  const [wiBuyerRating, setWiBuyerRating] = useState<string>("CLASS_150");
  const [wiStatJur, setWiStatJur] = useState<string>("ATEX_EU");
  const [wiStatMedium, setWiStatMedium] = useState<string>("GAS_VAPOUR_G");
  const [safetyBusy, setSafetyBusy] = useState<boolean>(false);
  const [safetyError, setSafetyError] = useState<string | null>(null);
  const [safetyResult, setSafetyResult] = useState<SafetyWhatIfResponseDto | null>(null);

  const [prefMode, setPrefMode] = useState<"FLUID_HUMILITY" | "PREFERENCE_TIEBREAKER">("FLUID_HUMILITY");
  const [prefFamily, setPrefFamily] = useState<string>(defaultFamilyCode);
  const [prefFluid, setPrefFluid] = useState<string>("H2SO4");
  const [prefConcPct, setPrefConcPct] = useState<string>("");
  const [prefTempC, setPrefTempC] = useState<string>("55");
  const [prefQuoteMode, setPrefQuoteMode] = useState<"STRICT_RFQ" | "PROVISIONAL_BUDGETARY">("STRICT_RFQ");
  const [prefCorrosiveVeto, setPrefCorrosiveVeto] = useState<boolean>(false);
  const [prefBusy, setPrefBusy] = useState<boolean>(false);
  const [prefError, setPrefError] = useState<string | null>(null);
  const [prefResult, setPrefResult] = useState<PreferencesWhatIfResponseDto | null>(null);

  if (!open) return null;

  const noCompiledFamilies = compiledFamilyCount === 0;
  const speciesList = safetyOverview?.available_species ?? [];
  const familyOptions = (preferencesOverview?.application_ranks ?? []).map((a) => a.family_code);
  const resolveFam = (raw: string) => raw.trim() || defaultFamilyCode || familyOptions[0] || "";

  async function runSafety(overridePayload?: Record<string, unknown>): Promise<void> {
    setSafetyBusy(true);
    setSafetyError(null);
    try {
      const fam = resolveFam(safetyFamily) || null;
      const payload: Record<string, unknown> =
        overridePayload ??
        (safetyMode === "CORROSION"
          ? { mode: "CORROSION", family_code: fam, species_id: wiSpecies, concentration_pct: wiConcPct, operating_temp_c: wiTempC, primary_material_code: wiMaterial, window_shield_code: wiShield || null }
          : safetyMode === "BORE_AND_FLANGE"
            ? { mode: "BORE_AND_FLANGE", family_code: fam, nominal_dn: Number(wiDn) || 50, buyer_norm_standard: wiBuyerStd, buyer_rating_code: wiBuyerRating, instrument_norm_standard: wiBuyerStd, instrument_rating_code: wiBuyerRating, schedule_code: "SCH_80", operating_sg: "0.85" }
            : safetyMode === "STATUTORY_COMPLIANCE"
              ? { mode: "STATUTORY_COMPLIANCE", family_code: fam, requires_statutory_approval: true, jurisdiction_code: wiStatJur, atmosphere_medium: wiStatMedium }
              : { mode: safetyMode, family_code: fam, service_regime: "*", operating_pressure_bar_g: wiPressureBar, operating_temp_c: wiTempC });
      setSafetyResult(await onEvaluateSafetyWhatIf(payload));
    } catch (err) {
      setSafetyError(err instanceof Error ? err.message : String(err));
      setSafetyResult(null);
    } finally {
      setSafetyBusy(false);
    }
  }

  async function runPreferences(overridePayload?: Record<string, unknown>): Promise<void> {
    setPrefBusy(true);
    setPrefError(null);
    try {
      const fam = resolveFam(prefFamily) || null;
      const payload: Record<string, unknown> =
        overridePayload ??
        (prefMode === "FLUID_HUMILITY"
          ? { mode: "FLUID_HUMILITY", family_code: fam, raw_fluid_text: prefFluid, stated_conc_pct: prefConcPct.trim() || null, operating_temp_c: prefTempC.trim() || null, quote_mode: prefQuoteMode }
          : { mode: "PREFERENCE_TIEBREAKER", family_code: fam, corrosive_vetoes_standard_metals: prefCorrosiveVeto, buyer_requested_polymer_or_lined: false });
      setPrefResult(await onEvaluatePreferencesWhatIf(payload));
    } catch (err) {
      setPrefError(err instanceof Error ? err.message : String(err));
      setPrefResult(null);
    } finally {
      setPrefBusy(false);
    }
  }

  return (
    <div class="ap-sheet-backdrop" role="dialog" aria-modal="true" aria-label="Test Rules What-If Sandbox" data-testid="unified-what-if-sandbox-drawer" onClick={onClose}>
      <div class="ap-ql-sheet" onClick={(e) => e.stopPropagation()} style={{ padding: "22px", overflowY: "auto", background: "#FBFBFD" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", marginBottom: "14px" }}>
          <div>
            <strong style={{ fontSize: "16px", color: "#1D1D1F" }}>Test Rules (What-If Sandbox)</strong>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Zero-LLM deterministic check (&lt; 2 ms · 0 DB writes). Corrosion &amp; fluid humility run anytime; family checks unlock after Stage 2 compilation.
            </div>
          </div>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="close-what-if-drawer-btn" onClick={onClose}>
            <CloseIcon size={14} /><span>Close</span>
          </button>
        </div>

        <div class="ap-seg" style={{ marginBottom: "14px" }}>
          <button type="button" data-testid="what-if-tab-safety" class={`ap-seg-btn${activeTab === "SAFETY" ? " active" : ""}`} onClick={() => setActiveTab("SAFETY")}>
            Safety &amp; Envelopes <GlossarySup term="THREE_ZONE_THERMAL_MEET" />
          </button>
          <button type="button" data-testid="what-if-tab-preferences" class={`ap-seg-btn${activeTab === "PREFERENCES" ? " active" : ""}`} onClick={() => setActiveTab("PREFERENCES")}>
            Fluid Humility &amp; Tie-Break <GlossarySup term="INTERVAL_FLUID_HUMILITY" />
          </button>
        </div>

        {activeTab === "SAFETY" ? (
          <div data-testid="safety-what-if-sandbox" style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              {SAFETY_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  disabled={m.needsFamily && noCompiledFamilies}
                  title={m.needsFamily && noCompiledFamilies ? "Compile >= 1 family in Stage 2 first" : m.label}
                  class={`ap-btn ap-btn-sm ${safetyMode === m.id ? "ap-btn-primary" : "ap-btn-ghost"}`}
                  onClick={() => { setSafetyMode(m.id); setSafetyError(null); setSafetyResult(null); }}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {noCompiledFamilies && (
              <div style={{ fontSize: "11.5px", color: "#92400E", background: "#FFFDF5", border: "1px solid #FDE68A", borderRadius: "8px", padding: "7px 10px" }}>
                2D Corrosion runs on Day 0. Family-dependent modes (P-T, Bore &amp; Flange, Statutory) unlock after compiling ≥ 1 family in Stage 2.
              </div>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "8px", padding: "12px", borderRadius: "10px", background: "#FFFFFF", border: "1px solid rgba(0,0,0,0.08)" }}>
              {safetyMode !== "CORROSION" && (
                <label style={{ fontSize: "11.5px", color: "#424245" }}>
                  Compiled Family
                  <input type="text" class="ap-input" value={safetyFamily} onInput={(e) => setSafetyFamily((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
              )}
              {safetyMode === "CORROSION" && (
                <>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Chemical Species
                    <select class="ap-input" data-testid="what-if-species-select" value={wiSpecies} onChange={(e) => setWiSpecies((e.target as HTMLSelectElement).value)}>
                      {speciesList.map((sp) => (
                        <option key={sp.species_id} value={sp.species_id}>{sp.species_id} — {sp.canonical_name}</option>
                      ))}
                      {speciesList.length === 0 && <option value="H2SO4">H2SO4</option>}
                    </select>
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Concentration (%)
                    <input type="text" class="ap-input ap-tabular" value={wiConcPct} onInput={(e) => setWiConcPct((e.target as HTMLInputElement).value)} />
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Primary Material
                    <input type="text" class="ap-input" value={wiMaterial} onInput={(e) => setWiMaterial((e.target as HTMLInputElement).value.toUpperCase())} />
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Window Shield (opt.)
                    <input type="text" class="ap-input" value={wiShield} placeholder="OPTICAL_WINDOW_SHIELD" onInput={(e) => setWiShield((e.target as HTMLInputElement).value)} />
                  </label>
                </>
              )}
              {safetyMode === "PT_ENVELOPE" && (
                <label style={{ fontSize: "11.5px", color: "#424245" }}>
                  Pressure (bar_g)
                  <input type="text" class="ap-input ap-tabular" value={wiPressureBar} onInput={(e) => setWiPressureBar((e.target as HTMLInputElement).value)} />
                </label>
              )}
              {(safetyMode === "CORROSION" || safetyMode === "PT_ENVELOPE") && (
                <label style={{ fontSize: "11.5px", color: "#424245" }}>
                  Temp (°C)
                  <input type="text" class="ap-input ap-tabular" value={wiTempC} onInput={(e) => setWiTempC((e.target as HTMLInputElement).value)} />
                </label>
              )}
              {safetyMode === "BORE_AND_FLANGE" && (
                <>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Nominal DN
                    <input type="text" class="ap-input ap-tabular" value={wiDn} onInput={(e) => setWiDn((e.target as HTMLInputElement).value)} />
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Buyer Standard
                    <input type="text" class="ap-input" value={wiBuyerStd} onInput={(e) => setWiBuyerStd((e.target as HTMLInputElement).value)} />
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Rating
                    <input type="text" class="ap-input" value={wiBuyerRating} onInput={(e) => setWiBuyerRating((e.target as HTMLInputElement).value)} />
                  </label>
                </>
              )}
              {safetyMode === "STATUTORY_COMPLIANCE" && (
                <>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Jurisdiction
                    <input type="text" class="ap-input" value={wiStatJur} onInput={(e) => setWiStatJur((e.target as HTMLInputElement).value.toUpperCase())} />
                  </label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    Medium
                    <select class="ap-input" value={wiStatMedium} onChange={(e) => setWiStatMedium((e.target as HTMLSelectElement).value)}>
                      <option value="GAS_VAPOUR_G">GAS_VAPOUR_G</option>
                      <option value="COMBUSTIBLE_DUST_D">COMBUSTIBLE_DUST_D</option>
                      <option value="STEAM_PRESSURE_VESSEL">STEAM_PRESSURE_VESSEL</option>
                    </select>
                  </label>
                </>
              )}
            </div>

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" data-testid="run-safety-what-if-btn" disabled={safetyBusy || (safetyMode !== "CORROSION" && noCompiledFamilies)} onClick={() => void runSafety()}>
                {safetyBusy ? "Evaluating…" : "Evaluate Safety What-If"}
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                data-testid="preset-hf-corrosion-btn"
                onClick={() => {
                  setSafetyMode("CORROSION");
                  setWiSpecies("HF"); setWiConcPct("5"); setWiTempC("30"); setWiMaterial("CS"); setWiShield("OPTICAL_WINDOW_SHIELD");
                  void runSafety({ mode: "CORROSION", family_code: null, species_id: "HF", concentration_pct: "5", operating_temp_c: "30", primary_material_code: "CS", window_shield_code: "OPTICAL_WINDOW_SHIELD" });
                }}
              >
                Preset: 5% HF on CS
              </button>
            </div>

            {(safetyResult || safetyError) && (
              <div data-testid="safety-what-if-verdict" style={{ padding: "12px 14px", borderRadius: "10px", background: safetyError ? "#FEF2F2" : "#FFFFFF", border: `1px solid ${safetyError ? "#FCA5A5" : "rgba(0,0,0,0.10)"}`, fontSize: "12.5px" }}>
                {safetyError && <div style={{ color: "#B91C1C", display: "flex", alignItems: "center", gap: "6px" }}><AlertIcon size={14} /><span>{safetyError}</span></div>}
                {safetyResult?.corrosion_verdict && (
                  <div>
                    <strong>2D Corrosion Verdict: {safetyResult.corrosion_verdict.overall_verdict}</strong>
                    {safetyResult.corrosion_verdict.role_results.map((r, i) => (
                      <div key={i} style={{ marginTop: "4px", color: r.verdict_state === "INCOMPATIBLE_VETO" ? "#B91C1C" : "#424245" }}>
                        • <strong>{r.wetted_role}</strong> ({r.evaluated_material_code}): {r.verdict_state} — {r.degradation_mechanism} ({r.citation_ref})
                      </div>
                    ))}
                  </div>
                )}
                {safetyResult?.pt_verdict && <div><strong>P-T Verdict: {safetyResult.pt_verdict.status}</strong> (MAWP {safetyResult.pt_verdict.effective_p_max_bar_g ?? "ABSTAIN"} bar_g)</div>}
                {safetyResult?.clearance_verdict && <div><strong>Clearance Verdict: {safetyResult.clearance_verdict.attention}</strong> — {safetyResult.clearance_verdict.detail}</div>}
                {safetyResult?.statutory_verdict && <div><strong>Statutory Verdict: {safetyResult.statutory_verdict.attention}</strong> — {safetyResult.statutory_verdict.detail}</div>}
              </div>
            )}
          </div>
        ) : (
          <div data-testid="preferences-what-if-panel" style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              <button type="button" class={`ap-btn ap-btn-sm ${prefMode === "FLUID_HUMILITY" ? "ap-btn-primary" : "ap-btn-ghost"}`} onClick={() => { setPrefMode("FLUID_HUMILITY"); setPrefError(null); setPrefResult(null); }}>
                Fluid Humility (DT-01..03)
              </button>
              <button type="button" disabled={noCompiledFamilies} title={noCompiledFamilies ? "Compile >= 1 family in Stage 2 first" : "6-Tuple Tie-Break"} class={`ap-btn ap-btn-sm ${prefMode === "PREFERENCE_TIEBREAKER" ? "ap-btn-primary" : "ap-btn-ghost"}`} onClick={() => { setPrefMode("PREFERENCE_TIEBREAKER"); setPrefError(null); setPrefResult(null); }}>
                6-Tuple Tie-Break (DT-06)
              </button>
            </div>

            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="preset-hcl-dominant-btn" onClick={() => void runPreferences({ mode: "FLUID_HUMILITY", family_code: null, raw_fluid_text: "HCl", stated_conc_pct: null, operating_temp_c: "40", quote_mode: "STRICT_RFQ" })}>
                HCl @ 40°C
              </button>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="preset-h2so4-split-btn" onClick={() => void runPreferences({ mode: "FLUID_HUMILITY", family_code: null, raw_fluid_text: "H2SO4", stated_conc_pct: null, operating_temp_c: "55", quote_mode: "STRICT_RFQ" })}>
                H2SO4 @ 55°C
              </button>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="preset-hf-veto-btn" onClick={() => void runPreferences({ mode: "FLUID_HUMILITY", family_code: null, raw_fluid_text: "Acidic HF Pickling Effluent", stated_conc_pct: null, operating_temp_c: "45", primary_buyer_moc: "MONEL_400", include_optical_window: true, quote_mode: "STRICT_RFQ" })}>
                HF Optical Veto
              </button>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", padding: "12px", borderRadius: "10px", background: "#FFFFFF", border: "1px solid rgba(0,0,0,0.08)" }}>
              {prefMode === "FLUID_HUMILITY" ? (
                <>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>Enquiry Fluid Text<input type="text" class="ap-input" value={prefFluid} onInput={(e) => setPrefFluid((e.target as HTMLInputElement).value)} /></label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>Conc. wt% (opt.)<input type="text" class="ap-input" value={prefConcPct} onInput={(e) => setPrefConcPct((e.target as HTMLInputElement).value)} /></label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>Temp (°C)<input type="text" class="ap-input ap-tabular" value={prefTempC} onInput={(e) => setPrefTempC((e.target as HTMLInputElement).value)} /></label>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>
                    RFQ Mode
                    <select class="ap-input" value={prefQuoteMode} onChange={(e) => setPrefQuoteMode((e.target as HTMLSelectElement).value as "STRICT_RFQ" | "PROVISIONAL_BUDGETARY")}>
                      <option value="STRICT_RFQ">STRICT_RFQ</option>
                      <option value="PROVISIONAL_BUDGETARY">PROVISIONAL_BUDGETARY</option>
                    </select>
                  </label>
                </>
              ) : (
                <>
                  <label style={{ fontSize: "11.5px", color: "#424245" }}>Family Code<input type="text" class="ap-input" value={prefFamily} onInput={(e) => setPrefFamily((e.target as HTMLInputElement).value.toUpperCase())} /></label>
                  <label style={{ fontSize: "12px", display: "inline-flex", alignItems: "center", gap: "6px" }}>
                    <input type="checkbox" checked={prefCorrosiveVeto} onChange={(e) => setPrefCorrosiveVeto((e.target as HTMLInputElement).checked)} />
                    <span>Corrosive vetoes standard metals</span>
                  </label>
                </>
              )}
            </div>

            <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" data-testid="run-preferences-what-if-btn" disabled={prefBusy || (prefMode === "PREFERENCE_TIEBREAKER" && noCompiledFamilies)} onClick={() => void runPreferences()}>
              {prefBusy ? "Evaluating…" : "Run Preferences What-If"}
            </button>

            {(prefResult || prefError) && (
              <div data-testid="preferences-what-if-verdict" style={{ padding: "12px 14px", borderRadius: "10px", background: prefError ? "#FEF2F2" : "#FFFFFF", border: `1px solid ${prefError ? "#FCA5A5" : "rgba(0,0,0,0.10)"}`, fontSize: "12px" }}>
                {prefError && <div style={{ color: "#B91C1C" }}>{prefError}</div>}
                {prefResult?.humility_report && (
                  <div data-testid="humility-what-if-result">
                    <strong>Regime: <code>{prefResult.humility_report.fluid_regime}</code> · Dominance: <code>{prefResult.humility_report.interval_dominance.state}</code> · {prefResult.humility_report.overall_attention}</strong>
                    {prefResult.humility_report.role_outcomes.map((ro) => (
                      <div key={ro.wetted_role} style={{ marginTop: "4px" }}><strong>{ro.wetted_role}:</strong> <code>{ro.selected_material_or_token}</code> ({ro.attention})</div>
                    ))}
                  </div>
                )}
                {prefResult?.winner && (
                  <div style={{ marginTop: "6px" }}>Winner: <strong>{prefResult.winner.model_code}</strong> ({prefResult.winner.wetted_material_code}) · Rule <code>{prefResult.dt06_rule_id}</code></div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Props-Pure House Preferences, Rupee-Free `v2` Pricing Hooks & Fluid-Humility Studio Panel
 * (`web/src/screens/Screen5SupplyStudio/panels/PreferencesAndHooksPanel.tsx` — `CA-11.4` / `Q-SS-07, Q-SS-10`).
 *
 * Strictly props-pure (`0` client network imports, `0` browser storage, `0` raw HTML, `0` floats).
 */

import { useState } from "preact/hooks";
import { AlertIcon, CheckCircleIcon, RefreshIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type {
  LeadTimeTierCode,
  MaterialCostProxyTierDto,
  PreferencesStudioOverviewDto,
  PreferencesWhatIfResponseDto,
  SlotOptionPreferenceDto,
} from "../../../types/api";

export interface PreferencesAndHooksPanelProps {
  overview: PreferencesStudioOverviewDto | null;
  loading: boolean;
  canCuratePreferences: boolean;
  stage1HouseOnly?: boolean;
  slotOnlyFamilyCode?: string | null;
  materialPickOrderPreview?: readonly string[];
  onRefresh: (familyCode?: string, partition?: string) => void;
  onUpdateMaterialTier: (params: {
    materialCode: string;
    costProxyRank: number;
    materialLexorank?: string | null;
    leadTimeTier?: string | null;
    v2MaterialMultiplierKey?: string | null;
    rationale?: string;
  }) => Promise<void>;
  onUpdateSlotPreference: (params: {
    familyCode: string;
    variantPartitionKey?: string;
    slotId: string;
    optionCodeToken: string;
    costProxyRank: number;
    optionLexorank?: string | null;
    skuCostCode?: string | null;
    adderFormulaHookId?: string | null;
    leadTimeTier?: string | null;
    rationale?: string;
  }) => Promise<void>;
  onEvaluateWhatIf: (payload: Record<string, unknown>) => Promise<PreferencesWhatIfResponseDto>;
}

export function PreferencesAndHooksPanel(props: PreferencesAndHooksPanelProps) {
  const {
    overview,
    loading,
    canCuratePreferences,
    stage1HouseOnly = false,
    slotOnlyFamilyCode = null,
    materialPickOrderPreview = [],
    onRefresh,
    onUpdateMaterialTier,
    onUpdateSlotPreference,
    onEvaluateWhatIf,
  } = props;

  const [dragMaterialCode, setDragMaterialCode] = useState<string | null>(null);
  const [editingMaterialCode, setEditingMaterialCode] = useState<string | null>(null);
  const [matRankDraft, setMatRankDraft] = useState<string>("");
  const [matHookDraft, setMatHookDraft] = useState<string>("");
  const [matLeadDraft, setMatLeadDraft] = useState<LeadTimeTierCode>("STD_2_4_WKS");
  const [savingMaterial, setSavingMaterial] = useState<boolean>(false);

  const [editingSlotKey, setEditingSlotKey] = useState<string | null>(null);
  const [slotRankDraft, setSlotRankDraft] = useState<string>("");
  const [slotHookDraft, setSlotHookDraft] = useState<string>("");
  const [savingSlot, setSavingSlot] = useState<boolean>(false);

  // Interactive Fluid-Fog Humility & Service-Track Tie-Break What-If state
  const [simMode, setSimMode] = useState<"FLUID_HUMILITY" | "PREFERENCE_TIEBREAKER">("FLUID_HUMILITY");
  const [simFamilyCode, setSimFamilyCode] = useState<string>("");
  const [simFluidText, setSimFluidText] = useState<string>("H2SO4");
  const [simConcPct, setSimConcPct] = useState<string>("");
  const [simTempC, setSimTempC] = useState<string>("55");
  const [simBuyerMoc, setSimBuyerMoc] = useState<string>("");
  const [simQuoteMode, setSimQuoteMode] = useState<"STRICT_RFQ" | "PROVISIONAL_BUDGETARY">("STRICT_RFQ");
  const [simSlurryFlag, setSimSlurryFlag] = useState<boolean>(false);
  const [simCorrosiveVeto, setSimCorrosiveVeto] = useState<boolean>(false);
  const [simBuyerPolymer, setSimBuyerPolymer] = useState<boolean>(false);
  const [simBusy, setSimBusy] = useState<boolean>(false);
  const [simError, setSimError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<PreferencesWhatIfResponseDto | null>(null);

  const tiers = overview?.material_tiers ?? [];
  const appRanks = overview?.application_ranks ?? [];
  const slotPrefs = overview?.family_slot_preferences ?? [];
  const pickOrderSummary =
    tiers.length > 0
      ? tiers.map((m) => m.material_code)
      : [...materialPickOrderPreview];

  function beginEditMaterial(row: MaterialCostProxyTierDto): void {
    setEditingMaterialCode(row.material_code);
    setMatRankDraft(String(row.cost_proxy_rank));
    setMatHookDraft(row.v2_material_multiplier_key);
    setMatLeadDraft(row.lead_time_tier);
  }

  async function handleSaveMaterial(row: MaterialCostProxyTierDto): Promise<void> {
    const parsedRank = Number.parseInt(matRankDraft.trim(), 10);
    if (Number.isNaN(parsedRank) || parsedRank < 0) {
      return;
    }
    setSavingMaterial(true);
    try {
      await onUpdateMaterialTier({
        materialCode: row.material_code,
        costProxyRank: parsedRank,
        leadTimeTier: matLeadDraft,
        v2MaterialMultiplierKey: matHookDraft.trim(),
        rationale: `Updated ${row.material_code} cost-proxy rank=${parsedRank} / v2 hook in Screen 5B.`,
      });
      setEditingMaterialCode(null);
    } finally {
      setSavingMaterial(false);
    }
  }

  async function handleReorderMaterial(targetIdx: number, sourceIdx: number): Promise<void> {
    if (!canCuratePreferences || targetIdx === sourceIdx || targetIdx < 0 || targetIdx >= tiers.length) {
      return;
    }
    const moving = tiers[sourceIdx];
    const target = tiers[targetIdx];
    if (!moving || !target) {
      return;
    }
    // Step into an unambiguous integer rank slot adjacent to target (`|argmin| == 1`)
    const nextRank =
      targetIdx < sourceIdx
        ? Math.max(1, target.cost_proxy_rank - 2)
        : target.cost_proxy_rank + 2;
    setSavingMaterial(true);
    try {
      await onUpdateMaterialTier({
        materialCode: moving.material_code,
        costProxyRank: nextRank,
        materialLexorank: `${String(nextRank).padStart(4, "0")}.${moving.material_code}`,
        rationale: `Re-ranked ${moving.material_code} relative to ${target.material_code} in Screen 5B.`,
      });
    } finally {
      setSavingMaterial(false);
    }
  }

  function beginEditSlot(row: SlotOptionPreferenceDto): void {
    setEditingSlotKey(`${row.slot_id}:${row.option_code_token}`);
    setSlotRankDraft(String(row.cost_proxy_rank));
    setSlotHookDraft(row.pricing_hook.sku_cost_code);
  }

  async function handleSaveSlot(row: SlotOptionPreferenceDto): Promise<void> {
    const parsedRank = Number.parseInt(slotRankDraft.trim(), 10);
    if (Number.isNaN(parsedRank) || parsedRank < 0) {
      return;
    }
    setSavingSlot(true);
    try {
      await onUpdateSlotPreference({
        familyCode: row.family_code,
        variantPartitionKey: row.variant_partition_key,
        slotId: row.slot_id,
        optionCodeToken: row.option_code_token,
        costProxyRank: parsedRank,
        skuCostCode: slotHookDraft.trim(),
        rationale: `Updated ${row.family_code}.${row.slot_id}.${row.option_code_token} rank=${parsedRank} / v2 hook.`,
      });
      setEditingSlotKey(null);
    } finally {
      setSavingSlot(false);
    }
  }

  async function runSimulator(overridePayload?: Record<string, unknown>): Promise<void> {
    setSimBusy(true);
    setSimError(null);
    try {
      const payload: Record<string, unknown> =
        overridePayload ??
        (simMode === "FLUID_HUMILITY"
          ? {
              mode: "FLUID_HUMILITY",
              family_code: simFamilyCode,
              raw_fluid_text: simFluidText,
              stated_conc_pct: simConcPct.trim() || null,
              operating_temp_c: simTempC.trim() || null,
              primary_buyer_moc: simBuyerMoc.trim() || null,
              quote_mode: simQuoteMode,
              media_physical_flags: simSlurryFlag ? ["SLURRY_SUSPENDED_SOLIDS"] : [],
            }
          : {
              mode: "PREFERENCE_TIEBREAKER",
              family_code: simFamilyCode,
              corrosive_vetoes_standard_metals: simCorrosiveVeto,
              buyer_requested_polymer_or_lined: simBuyerPolymer,
            });
      const res = await onEvaluateWhatIf(payload);
      setSimResult(res);
    } catch (err) {
      setSimError(err instanceof Error ? err.message : String(err));
    } finally {
      setSimBusy(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="preferences-and-hooks-panel">
      {/* Top DRG 268-State & Check C7 Commercial Firewall Summary Strip */}
      <section class="ap-card" style={{ padding: "16px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <strong style={{ fontSize: "15px", color: "#1D1D1F" }}>
                House Tie-Breaking Ranks, Rupee-Free v2 Hooks &amp; DT-01..06 Proof
              </strong>
              <GlossarySup term="SIX_TUPLE_TIEBREAKER" />
              <span
                data-testid="check-c7-status-badge"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "5px",
                  padding: "3px 9px",
                  borderRadius: "999px",
                  fontSize: "11px",
                  fontWeight: 600,
                  background: overview?.check_c7_passed ? "#E8F8EE" : "#FEF2F2",
                  color: overview?.check_c7_passed ? "#15803D" : "#B91C1C",
                }}
              >
                {overview?.check_c7_passed ? <CheckCircleIcon size={12} /> : <AlertIcon size={12} />}
                <span>
                  {overview?.check_c7_passed
                    ? `Check C7 Verified · ${overview.drg_total_unique_states} DRG States · 0 Currency Leaks`
                    : "Check C7 Attention Needed"}
                </span>
              </span>
            </div>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "4px" }}>
              Service-track material preference (<code>DT-06</code>: Boiler CS first · Industrial Water SS304 first · Corrosive/Sump Polymer first) + symbolic Phase-2 cost keys (<code>Wall 1</code>: zero INR/Rs/₹ literals allowed).
            </div>
          </div>

          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            disabled={loading}
            onClick={() => onRefresh(overview?.selected_family_code, overview?.selected_partition)}
          >
            <RefreshIcon size={13} />
            <span>{loading ? "Refreshing…" : "Refresh"}</span>
          </button>
        </div>
      </section>

      {/* Main 2-Column Workspace: Left = Drag-to-Rank Material & Slot Hooks; Right = Fluid-Fog & Tie-Break Simulator */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: stage1HouseOnly || slotOnlyFamilyCode ? "1fr" : "repeat(auto-fit, minmax(440px, 1fr))",
          gap: "16px",
          alignItems: "start",
        }}
      >
        {/* Left Column: Material Cost-Proxy Tiers + Per-Family Slot Preferences */}
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {!slotOnlyFamilyCode && (
          <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="material-tiers-table">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                    {stage1HouseOnly ? "3. House Material Preference Tiers (Drag or ↑/↓ to Re-Rank)" : "1. House Material Cost-Proxy Tiers (Drag or ↑/↓ to Re-Rank)"}
                  </strong>
                  <span style={{ fontSize: "10.5px", fontWeight: 600, padding: "2px 8px", borderRadius: "999px", background: "#EBF5FF", color: "#0071E3" }}>
                    Solo Steward
                  </span>
                </div>
                <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
                  Ordinal rank breaks ties inside the chosen service track; symbolic <code>v2</code> multiplier key rejects any currency literal (INR-free).
                </div>
              </div>
              <span style={{ fontSize: "11px", color: "#6E6E73", fontWeight: 600 }}>
                {tiers.length} materials
              </span>
            </div>

            {pickOrderSummary.length > 0 && (
              <div
                data-testid="material-pick-order-summary"
                style={{
                  marginBottom: "10px",
                  padding: "8px 12px",
                  borderRadius: "8px",
                  background: "#F5F5F7",
                  fontSize: "11.5px",
                  color: "#424245",
                  lineHeight: 1.45,
                }}
              >
                <strong>Live Default Pick-Order ({pickOrderSummary.length} alloys):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
                  {pickOrderSummary.join(" → ")}
                </code>
              </div>
            )}

            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
                <thead>
                  <tr style={{ borderBottom: "1px solid rgba(0,0,0,0.08)", textAlign: "left", color: "#6E6E73" }}>
                    <th style={{ padding: "6px 6px" }}>Order</th>
                    <th style={{ padding: "6px 6px" }}>Material</th>
                    <th style={{ padding: "6px 6px" }}>Track</th>
                    <th style={{ padding: "6px 6px" }}>Rank</th>
                    <th style={{ padding: "6px 6px" }}>v2 Hook Key (Rupee-Free)</th>
                    <th style={{ padding: "6px 6px" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {tiers.map((row, idx) => {
                    const isEditing = editingMaterialCode === row.material_code;
                    return (
                      <tr
                        key={row.material_code}
                        draggable={canCuratePreferences && !isEditing}
                        onDragStart={() => setDragMaterialCode(row.material_code)}
                        onDragOver={(ev) => ev.preventDefault()}
                        onDrop={() => {
                          if (!dragMaterialCode) {
                            return;
                          }
                          const srcIdx = tiers.findIndex((m) => m.material_code === dragMaterialCode);
                          setDragMaterialCode(null);
                          if (srcIdx >= 0 && srcIdx !== idx) {
                            void handleReorderMaterial(idx, srcIdx);
                          }
                        }}
                        style={{
                          borderBottom: "1px solid rgba(0,0,0,0.05)",
                          background: dragMaterialCode === row.material_code ? "#EBF5FF" : "transparent",
                        }}
                      >
                        <td style={{ padding: "7px 6px", whiteSpace: "nowrap" }}>
                          <button
                            type="button"
                            class="ap-btn ap-btn-ghost ap-btn-sm"
                            disabled={!canCuratePreferences || savingMaterial || idx === 0}
                            title="Move material up (prefer earlier)"
                            onClick={() => void handleReorderMaterial(idx - 1, idx)}
                            style={{ padding: "2px 6px", marginRight: "3px" }}
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            class="ap-btn ap-btn-ghost ap-btn-sm"
                            disabled={!canCuratePreferences || savingMaterial || idx === tiers.length - 1}
                            title="Move material down"
                            onClick={() => void handleReorderMaterial(idx + 1, idx)}
                            style={{ padding: "2px 6px" }}
                          >
                            ↓
                          </button>
                        </td>
                        <td style={{ padding: "7px 6px" }}>
                          <strong>{row.material_code}</strong>
                          <div style={{ fontSize: "11px", color: "#6E6E73" }}>{row.display_label}</div>
                        </td>
                        <td style={{ padding: "7px 6px", fontSize: "11px", color: "#424245" }}>
                          {row.material_track_group}
                        </td>
                        <td style={{ padding: "7px 6px" }}>
                          {isEditing ? (
                            <input
                              type="number"
                              class="ap-input"
                              data-testid={`mat-rank-input-${row.material_code}`}
                              value={matRankDraft}
                              onInput={(e) => setMatRankDraft((e.target as HTMLInputElement).value)}
                              style={{ width: "68px", padding: "3px 6px", fontSize: "12px" }}
                            />
                          ) : (
                            <code style={{ fontFamily: "var(--ap-mono)", fontWeight: 600 }}>
                              {row.cost_proxy_rank}
                            </code>
                          )}
                        </td>
                        <td style={{ padding: "7px 6px" }}>
                          {isEditing ? (
                            <input
                              type="text"
                              class="ap-input"
                              data-testid={`mat-hook-input-${row.material_code}`}
                              value={matHookDraft}
                              onInput={(e) => setMatHookDraft((e.target as HTMLInputElement).value)}
                              style={{ width: "165px", padding: "3px 6px", fontSize: "11.5px", fontFamily: "var(--ap-mono)" }}
                            />
                          ) : (
                            <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px", color: "#0071E3" }}>
                              {row.v2_material_multiplier_key}
                            </code>
                          )}
                        </td>
                        <td style={{ padding: "7px 6px", whiteSpace: "nowrap" }}>
                          {isEditing ? (
                            <div style={{ display: "inline-flex", gap: "4px" }}>
                              <button
                                type="button"
                                class="ap-btn ap-btn-primary ap-btn-sm"
                                data-testid={`mat-save-btn-${row.material_code}`}
                                disabled={savingMaterial}
                                onClick={() => void handleSaveMaterial(row)}
                              >
                                Pin
                              </button>
                              <button
                                type="button"
                                class="ap-btn ap-btn-ghost ap-btn-sm"
                                onClick={() => setEditingMaterialCode(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              data-testid={`mat-edit-btn-${row.material_code}`}
                              disabled={!canCuratePreferences}
                              onClick={() => beginEditMaterial(row)}
                            >
                              Edit
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          )}

          {/* Per-Family Slot Option Ranks & Symbolic v2 Hooks */}
          {!stage1HouseOnly && (
          <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="slot-preferences-table">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
              <div>
                <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                  2. Family Slot Option Ranks &amp; Symbolic v2 Hooks
                </strong>
                <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                  {overview?.total_slot_preference_count ?? 0} total lowered slot options across compiled families.
                </div>
              </div>

              <select
                class="ap-input"
                aria-label="Select family for slot preferences"
                value={`${overview?.selected_family_code ?? ""}:${overview?.selected_partition ?? "ROOT"}`}
                onChange={(e) => {
                  const [fc, pk] = (e.target as HTMLSelectElement).value.split(":");
                  if (fc) {
                    onRefresh(fc, pk || "ROOT");
                  }
                }}
                style={{ width: "auto", minWidth: "180px", padding: "5px 10px", fontSize: "12px" }}
              >
                {appRanks.map((a) => (
                  <option
                    key={`${a.family_code}:${a.variant_partition_key}`}
                    value={`${a.family_code}:${a.variant_partition_key}`}
                  >
                    {a.family_code} ({a.variant_partition_key}) · {a.family_default_material_track}
                  </option>
                ))}
              </select>
            </div>

            <div style={{ maxHeight: "290px", overflowY: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
                <thead>
                  <tr style={{ borderBottom: "1px solid rgba(0,0,0,0.08)", textAlign: "left", color: "#6E6E73" }}>
                    <th style={{ padding: "6px 6px" }}>Slot</th>
                    <th style={{ padding: "6px 6px" }}>Option</th>
                    <th style={{ padding: "6px 6px" }}>Rank</th>
                    <th style={{ padding: "6px 6px" }}>v2 Hook</th>
                    <th style={{ padding: "6px 6px" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {slotPrefs.slice(0, 40).map((sp) => {
                    const rowKey = `${sp.slot_id}:${sp.option_code_token}`;
                    const isEditing = editingSlotKey === rowKey;
                    return (
                      <tr key={rowKey} style={{ borderBottom: "1px solid rgba(0,0,0,0.05)" }}>
                        <td style={{ padding: "6px", fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
                          {sp.slot_id}
                        </td>
                        <td style={{ padding: "6px" }}>
                          <strong>{sp.option_code_token}</strong>{" "}
                          <span style={{ color: "#6E6E73", fontSize: "11px" }}>{sp.option_display_label}</span>
                        </td>
                        <td style={{ padding: "6px" }}>
                          {isEditing ? (
                            <input
                              type="number"
                              class="ap-input"
                              value={slotRankDraft}
                              onInput={(e) => setSlotRankDraft((e.target as HTMLInputElement).value)}
                              style={{ width: "64px", padding: "3px 6px", fontSize: "11.5px" }}
                            />
                          ) : (
                            <code style={{ fontFamily: "var(--ap-mono)" }}>{sp.cost_proxy_rank}</code>
                          )}
                        </td>
                        <td style={{ padding: "6px" }}>
                          {isEditing ? (
                            <input
                              type="text"
                              class="ap-input"
                              value={slotHookDraft}
                              onInput={(e) => setSlotHookDraft((e.target as HTMLInputElement).value)}
                              style={{ width: "150px", padding: "3px 6px", fontSize: "11px", fontFamily: "var(--ap-mono)" }}
                            />
                          ) : (
                            <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px", color: "#424245" }}>
                              {sp.pricing_hook.sku_cost_code}
                            </code>
                          )}
                        </td>
                        <td style={{ padding: "6px" }}>
                          {isEditing ? (
                            <button
                              type="button"
                              class="ap-btn ap-btn-primary ap-btn-sm"
                              disabled={savingSlot}
                              onClick={() => void handleSaveSlot(sp)}
                            >
                              Pin
                            </button>
                          ) : (
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              disabled={!canCuratePreferences}
                              onClick={() => beginEditSlot(sp)}
                            >
                              Edit
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          )}
        </div>

        {/* Right Column: Interactive Fluid-Fog Humility & Service-Track Tie-Break Simulator */}
        {!stage1HouseOnly && !slotOnlyFamilyCode && (
        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="preferences-what-if-panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
              <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                3. Fluid-Fog Humility &amp; Service-Track Tie-Break Simulator
              </strong>
              <GlossarySup term="INTERVAL_FLUID_HUMILITY" />
            </div>

            <div class="ap-seg">
              <button
                type="button"
                class={`ap-seg-btn${simMode === "FLUID_HUMILITY" ? " active" : ""}`}
                onClick={() => {
                  setSimMode("FLUID_HUMILITY");
                  setSimResult(null);
                }}
              >
                Fluid Humility (DT-01..03)
              </button>
              <button
                type="button"
                class={`ap-seg-btn${simMode === "PREFERENCE_TIEBREAKER" ? " active" : ""}`}
                onClick={() => {
                  setSimMode("PREFERENCE_TIEBREAKER");
                  setSimResult(null);
                }}
              >
                6-Tuple Tie-Break (DT-06)
              </button>
            </div>
          </div>

          {/* 1-Click Representative Engineering Presets */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", marginBottom: "12px" }}>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="preset-hcl-dominant-btn"
              onClick={() => {
                const fam = simFamilyCode.trim() || overview?.selected_family_code || slotPrefs[0]?.family_code || "";
                setSimMode("FLUID_HUMILITY");
                setSimFamilyCode(fam);
                setSimFluidText("HCl");
                setSimConcPct("");
                setSimTempC("40");
                setSimBuyerMoc("");
                setSimQuoteMode("STRICT_RFQ");
                setSimSlurryFlag(false);
                void runSimulator({
                  mode: "FLUID_HUMILITY",
                  family_code: fam,
                  raw_fluid_text: "HCl",
                  stated_conc_pct: null,
                  operating_temp_c: "40",
                  primary_buyer_moc: null,
                  quote_mode: "STRICT_RFQ",
                });
              }}
            >
              HCl @ 40°C (100% PP Cover)
            </button>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="preset-h2so4-split-btn"
              onClick={() => {
                const fam = simFamilyCode.trim() || overview?.selected_family_code || slotPrefs[0]?.family_code || "";
                setSimMode("FLUID_HUMILITY");
                setSimFamilyCode(fam);
                setSimFluidText("H2SO4");
                setSimConcPct("");
                setSimTempC("55");
                setSimBuyerMoc("");
                setSimQuoteMode("STRICT_RFQ");
                setSimSlurryFlag(false);
                void runSimulator({
                  mode: "FLUID_HUMILITY",
                  family_code: fam,
                  raw_fluid_text: "H2SO4",
                  stated_conc_pct: null,
                  operating_temp_c: "55",
                  primary_buyer_moc: null,
                  quote_mode: "STRICT_RFQ",
                });
              }}
            >
              H2SO4 @ 55°C (Split TQ)
            </button>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="preset-hf-veto-btn"
              onClick={() => {
                const fam = simFamilyCode.trim() || overview?.selected_family_code || slotPrefs[0]?.family_code || "";
                setSimMode("FLUID_HUMILITY");
                setSimFamilyCode(fam);
                setSimFluidText("Acidic HF Pickling Effluent");
                setSimConcPct("");
                setSimTempC("45");
                setSimBuyerMoc("MONEL_400");
                setSimQuoteMode("STRICT_RFQ");
                void runSimulator({
                  mode: "FLUID_HUMILITY",
                  family_code: fam,
                  raw_fluid_text: "Acidic HF Pickling Effluent",
                  stated_conc_pct: null,
                  operating_temp_c: "45",
                  primary_buyer_moc: "MONEL_400",
                  include_optical_window: true,
                  quote_mode: "STRICT_RFQ",
                });
              }}
            >
              HF Effluent (Buyer MOC Optical Window Veto)
            </button>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="preset-mlg-water-tiebreak-btn"
              onClick={() => {
                const fam = simFamilyCode.trim() || overview?.selected_family_code || slotPrefs[0]?.family_code || "";
                setSimMode("PREFERENCE_TIEBREAKER");
                setSimFamilyCode(fam);
                setSimCorrosiveVeto(false);
                setSimBuyerPolymer(false);
                void runSimulator({
                  mode: "PREFERENCE_TIEBREAKER",
                  family_code: fam,
                  corrosive_vetoes_standard_metals: false,
                  buyer_requested_polymer_or_lined: false,
                });
              }}
            >
              Water Tie-Break Preset (SS304 Winner)
            </button>
          </div>

          {simMode === "FLUID_HUMILITY" ? (
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px", marginBottom: "12px" }}>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Family Code
                <input
                  type="text"
                  class="ap-input"
                  value={simFamilyCode}
                  onInput={(e) => setSimFamilyCode((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Enquiry Fluid Text
                <input
                  type="text"
                  class="ap-input"
                  value={simFluidText}
                  onInput={(e) => setSimFluidText((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Stated Concentration wt% (blank = unspecified)
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Blank = test interval cover"
                  value={simConcPct}
                  onInput={(e) => setSimConcPct((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Operating Temp °C
                <input
                  type="text"
                  class="ap-input"
                  value={simTempC}
                  onInput={(e) => setSimTempC((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Buyer Explicit Wetted MOC (optional)
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Blank = vendor selects"
                  value={simBuyerMoc}
                  onInput={(e) => setSimBuyerMoc((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                RFQ Humility Mode
                <select
                  class="ap-input"
                  value={simQuoteMode}
                  onChange={(e) =>
                    setSimQuoteMode(
                      (e.target as HTMLSelectElement).value as "STRICT_RFQ" | "PROVISIONAL_BUDGETARY"
                    )
                  }
                  style={{ marginTop: "4px" }}
                >
                  <option value="STRICT_RFQ">STRICT_RFQ (Abstain &quot;Specify&quot; on Split)</option>
                  <option value="PROVISIONAL_BUDGETARY">PROVISIONAL_BUDGETARY (Hold Conservative)</option>
                </select>
              </label>
              <label style={{ gridColumn: "1 / -1", display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "12px" }}>
                <input
                  type="checkbox"
                  checked={simSlurryFlag}
                  onChange={(e) => setSimSlurryFlag((e.target as HTMLInputElement).checked)}
                />
                <span>Process media carries suspended slurry / solids (test DT-03 fouling guard)</span>
              </label>
            </div>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "10px", marginBottom: "12px" }}>
              <label style={{ fontSize: "11.5px", color: "#424245" }}>
                Family Code (specify canonical family code)
                <input
                  type="text"
                  class="ap-input"
                  value={simFamilyCode}
                  onInput={(e) => setSimFamilyCode((e.target as HTMLInputElement).value)}
                  style={{ marginTop: "4px" }}
                />
              </label>
              <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "12px" }}>
                <input
                  type="checkbox"
                  checked={simCorrosiveVeto}
                  onChange={(e) => setSimCorrosiveVeto((e.target as HTMLInputElement).checked)}
                />
                <span>Corrosive fluid vetoes standard CS / SS304 / SS316 metals</span>
              </label>
              <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "12px" }}>
                <input
                  type="checkbox"
                  checked={simBuyerPolymer}
                  onChange={(e) => setSimBuyerPolymer((e.target as HTMLInputElement).checked)}
                />
                <span>Buyer explicitly requested polymer or PTFE-lined construction</span>
              </label>
            </div>
          )}

          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            data-testid="run-preferences-what-if-btn"
            disabled={simBusy}
            onClick={() => void runSimulator()}
          >
            <span>{simBusy ? "Evaluating…" : "Run Deterministic What-If (< 2 ms · ₹0)"}</span>
          </button>

          {simError && (
            <div
              style={{
                marginTop: "10px",
                padding: "8px 12px",
                borderRadius: "8px",
                background: "#FEF2F2",
                color: "#B91C1C",
                fontSize: "12px",
              }}
            >
              {simError}
            </div>
          )}

          {simResult?.humility_report && (
            <div
              data-testid="humility-what-if-result"
              style={{
                marginTop: "12px",
                padding: "12px 14px",
                borderRadius: "10px",
                background: "#FBFBFD",
                border: "1px solid rgba(0,0,0,0.08)",
                fontSize: "12px",
                display: "flex",
                flexDirection: "column",
                gap: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "6px" }}>
                <strong>
                  Regime: <code>{simResult.humility_report.fluid_regime}</code> · Dominance:{" "}
                  <code>{simResult.humility_report.interval_dominance.state}</code>
                </strong>
                <span
                  style={{
                    fontWeight: 700,
                    color:
                      simResult.humility_report.overall_attention === "RED"
                        ? "#B91C1C"
                        : simResult.humility_report.overall_attention === "GREEN"
                          ? "#15803D"
                          : "#B45309",
                  }}
                >
                  {simResult.humility_report.overall_attention}
                </span>
              </div>

              {simResult.humility_report.role_outcomes.map((ro) => (
                <div
                  key={ro.wetted_role}
                  style={{
                    padding: "7px 10px",
                    borderRadius: "8px",
                    background: "#FFFFFF",
                    border: "1px solid rgba(0,0,0,0.06)",
                  }}
                >
                  <div>
                    <strong>{ro.wetted_role}:</strong>{" "}
                    <code style={{ fontWeight: 600 }}>{ro.selected_material_or_token}</code> ·{" "}
                    <span>{ro.attention}</span> · <code style={{ fontSize: "11px" }}>{ro.matched_rule_id}</code>
                  </div>
                  {ro.triggered_hazard_species.length > 0 && (
                    <div style={{ color: "#B91C1C", fontSize: "11.5px", marginTop: "2px" }}>
                      Constituent safety veto triggered by: {ro.triggered_hazard_species.join(", ")}
                    </div>
                  )}
                </div>
              ))}

              {simResult.humility_report.tq_messages.length > 0 && (
                <div style={{ color: "#B45309", fontSize: "11.5px" }}>
                  <strong>Pinpoint Technical Queries (DT-02):</strong>
                  <ul style={{ margin: "4px 0 0 18px", padding: 0 }}>
                    {simResult.humility_report.tq_messages.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {simResult?.winner && simResult.v2_pricing_key_bundle && (
            <div
              data-testid="tiebreaker-what-if-result"
              style={{
                marginTop: "12px",
                padding: "12px 14px",
                borderRadius: "10px",
                background: "#FBFBFD",
                border: "1px solid rgba(0,0,0,0.08)",
                fontSize: "12px",
                display: "flex",
                flexDirection: "column",
                gap: "6px",
              }}
            >
              <div>
                <strong>Unique Winner (|argmin J(y)| = 1):</strong>{" "}
                <code style={{ color: "#15803D", fontWeight: 700 }}>{simResult.winner.model_code}</code> (MOC:{" "}
                <code>{simResult.winner.wetted_material_code}</code>)
              </div>
              <div style={{ color: "#424245" }}>
                Track rule: <code>{simResult.dt06_rule_id}</code> → <code>{simResult.preferred_track}</code>
              </div>
              <div style={{ color: "#0071E3", fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
                v2 Keys: {simResult.v2_pricing_key_bundle.base_unit_cost_key} ·{" "}
                {simResult.v2_pricing_key_bundle.material_multiplier_key} ·{" "}
                {simResult.v2_pricing_key_bundle.governing_lead_time_tier}
              </div>
            </div>
          )}
        </section>
        )}
      </div>
    </div>
  );
}

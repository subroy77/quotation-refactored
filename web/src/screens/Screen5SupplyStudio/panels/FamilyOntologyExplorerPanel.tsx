/**
 * Props-Pure, Layout-Agnostic Family Ontology, `6`-Variant Morphology & Partner OEM Explorer Panel
 * (`web/src/screens/Screen5SupplyStudio/panels/FamilyOntologyExplorerPanel.tsx` — `CA-09.5` / `F3=A`).
 *
 * Authored strictly props-pure (`0` router/shell state coupling, `0` client persistence, `0` raw HTML)
 * so `#33 [CC-21]` mounts this panel directly into Zero-Tab `3` Calm Views with `0` component rewrites.
 */

import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { ChevronRightIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import { ReasoningSuperscript } from "../../../components/ReasoningSuperscript";
import type {
  CompiledFamilyExplorerCardDto,
  CompiledFamilyExplorerDetailDto,
  CorpusMorphologyArchetypeCode,
  DecodeModelCodeResponseDto,
  EvaluateOemDutyResponseDto,
  FamilyGuildTraceSummaryDto,
  MorphologySlotAstDto,
  ReconciliationConflictTicketDto,
  RollingBuildWorkspaceSummaryDto,
  SpatialProvenanceRefDto,
} from "../../../types/api";
import { familySupportsCadSimulator } from "../../../types/supplyPureGuards";
import { MorphologyAndCouplingGraph } from "./MorphologyAndCouplingGraph";

export type FamilyExplorerSubTab = "OVERVIEW" | "SLOTS_PREFS" | "JOINS" | "PROOF_DAG" | "CAD_SIM";

export interface FamilyOntologyExplorerPanelProps {
  workspace: RollingBuildWorkspaceSummaryDto | null;
  families: CompiledFamilyExplorerCardDto[];
  archetypeCounts: Record<string, number>;
  selectedDetail: CompiledFamilyExplorerDetailDto | null;
  conflicts: ReconciliationConflictTicketDto[];
  loadingList: boolean;
  loadingDetail: boolean;
  morphologyFilter: "ALL" | CorpusMorphologyArchetypeCode;
  searchQuery: string;
  activeSubTab?: FamilyExplorerSubTab;
  onChangeSubTab?: (tab: FamilyExplorerSubTab) => void;
  needsAttentionOnly?: boolean;
  onToggleNeedsAttentionOnly?: () => void;
  familyTrace?: FamilyGuildTraceSummaryDto | null;
  reanalyzingFamily?: boolean;
  onReanalyzeFamily?: (familyCode: string, sliceId: string, partition: string) => void;
  onAskSteer?: (familyCode: string, contextHint: string) => void;
  slotPreferencesContent?: ComponentChildren;
  crossSliceJoinsContent?: ComponentChildren;
  proofDagContent?: ComponentChildren;
  cadSimulatorContent?: ComponentChildren;
  onChangeMorphologyFilter: (next: "ALL" | CorpusMorphologyArchetypeCode) => void;
  onChangeSearchQuery: (next: string) => void;
  onSelectFamily: (familyCode: string, partitionKey: string) => void;
  onJumpToProvenance: (prov: SpatialProvenanceRefDto, label: string) => void;
  onDecodeModelCode: (params: {
    familyCode: string;
    partition: string;
    modelCode?: string;
    assignment?: Record<string, string>;
    expectedModelCode?: string;
  }) => Promise<DecodeModelCodeResponseDto>;
  onEvaluateOemDuty: (params: {
    familyCode: string;
    partition: string;
    pressureBarG: string;
    tempC: string;
    sg?: string;
    hazardousAreaRequired: boolean;
  }) => Promise<EvaluateOemDutyResponseDto>;
}

const ARCHETYPE_LABELS: Record<CorpusMorphologyArchetypeCode, { short: string; title: string }> = {
  M1_POSITIONAL_SLOT_CHAIN: { short: "M1 · Slot Chain", title: "Positional Slot Chain (M1)" },
  M2_DISCRETE_CATALOG_SKU: { short: "M2 · Discrete SKU", title: "Discrete Catalog SKU (M2)" },
  M3_ETO_QUESTIONNAIRE_SYSTEM: { short: "M3 · ETO Sheet", title: "Engineered-to-Order Questionnaire (M3)" },
  M4_COUPLED_PEER_ASSEMBLY: { short: "M4 · Coupled X", title: "Coupled Peer Assembly (M4)" },
  M5_BRANCHING_HOST_SUBGRAMMAR: { short: "M5 · Branching", title: "Branching Host Subgrammar (M5)" },
  M6_PARTNER_OEM_TUPLE_REF: { short: "M6 · Partner OEM", title: "Partner OEM Tuple Matrix (M6)" },
};

const FILTER_SEGMENTS: ReadonlyArray<{ id: "ALL" | CorpusMorphologyArchetypeCode; label: string }> = [
  { id: "ALL", label: "All Shapes" },
  { id: "M1_POSITIONAL_SLOT_CHAIN", label: "M1 Slot" },
  { id: "M2_DISCRETE_CATALOG_SKU", label: "M2 SKU" },
  { id: "M3_ETO_QUESTIONNAIRE_SYSTEM", label: "M3 ETO" },
  { id: "M4_COUPLED_PEER_ASSEMBLY", label: "M4 Coupled" },
  { id: "M5_BRANCHING_HOST_SUBGRAMMAR", label: "M5 Branch" },
  { id: "M6_PARTNER_OEM_TUPLE_REF", label: "M6 OEM" },
];

function formatPressureBasis(basis: string): string {
  if (basis === "ATMOSPHERIC_VENTED_ONLY") {
    return "0 bar_g Atmospheric / Vented Only";
  }
  if (basis === "MAWP_OPERATING") {
    return "Operating MAWP";
  }
  if (basis === "HYDROSTATIC_TEST_ONLY") {
    return "Shop Hydrostatic Test";
  }
  return "Ambient Operating";
}

function humanizeAuthorityTier(tier: string): string {
  switch (tier) {
    case "TIER_C1_PRIMARY":
      return "Primary Brochure (C1)";
    case "TIER_C2_EXTENSION_PEER":
      return "Accessory Supplement (C2)";
    case "TIER_C3_PARTNER_OEM":
      return "Partner OEM Brochure (C3)";
    case "TIER_C4_OVERVIEW_COMPENDIUM":
      return "Overview Compendium (C4)";
    default:
      return tier;
  }
}

function formatConservativeFloorPlainEnglish(val: unknown): string {
  if (val === null || val === undefined) {
    return "Abstained (0 fabricated SKUs) — Steward review required";
  }
  if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
    return String(val);
  }
  if (typeof val === "object") {
    const rec = val as Record<string, unknown>;
    if (rec["schema_inexpressible"] === true) {
      const reason = typeof rec["reason"] === "string" ? rec["reason"] : "Visual/diagram-only brochure section";
      return reason;
    }
    const parts: string[] = [];
    if (rec["material"]) parts.push(`Material ${String(rec["material"])}`);
    if (rec["t_max_c"]) parts.push(`Max Temp ${String(rec["t_max_c"])} °C`);
    if (rec["p_max_bar_g"]) parts.push(`Max Pressure ${String(rec["p_max_bar_g"])} bar_g`);
    if (parts.length > 0) {
      return `Clamped to conservative floor: ${parts.join(" · ")}`;
    }
    const kv = Object.entries(rec)
      .map(([k, v]) => `${k.replace(/_/g, " ")}=${String(v)}`)
      .join(" · ");
    return kv || "Conservative safety floor active";
  }
  return String(val);
}

function renderSlotCard(
  slot: MorphologySlotAstDto,
  onJumpToProvenance: (prov: SpatialProvenanceRefDto, label: string) => void
) {
  const tailEntries = Object.entries(slot.branch_tail_slots ?? {});
  return (
    <div
      key={slot.slot_id}
      style={{
        padding: "12px 14px",
        borderRadius: "12px",
        background: "#FBFBFD",
        border: "1px solid rgba(0,0,0,0.07)",
        display: "flex",
        flexDirection: "column",
        gap: "8px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
        <div>
          <span
            style={{
              fontFamily: "var(--ap-mono)",
              fontSize: "10.5px",
              padding: "2px 6px",
              borderRadius: "6px",
              background: "#F5F5F7",
              color: "#6E6E73",
              marginRight: "8px",
            }}
          >
            #{slot.lexorank_order}
          </span>
          <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>{slot.slot_label}</strong>
        </div>
        {slot.is_branch_discriminator && (
          <span
            style={{
              fontSize: "10.5px",
              fontWeight: 600,
              padding: "2px 8px",
              borderRadius: "999px",
              background: "#EBF5FF",
              color: "#0071E3",
            }}
          >
            Branch Discriminator
          </span>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
        {slot.options.map((opt) => (
          <span
            key={opt.code_token}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "4px 9px",
              borderRadius: "8px",
              background: "#FFFFFF",
              border: "1px solid rgba(0,0,0,0.09)",
              fontSize: "11.5px",
              color: "#1D1D1F",
            }}
          >
            <code style={{ fontFamily: "var(--ap-mono)", fontWeight: 700, color: "#0071E3" }}>
              {opt.code_token}
            </code>
            <span style={{ color: "#424245" }}>{opt.display_label}</span>
            {opt.provenance && (
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => onJumpToProvenance(opt.provenance!, `${slot.slot_label}: ${opt.code_token}`)}
                style={{ padding: "1px 5px", fontSize: "10px", minHeight: "20px" }}
              >
                [p.{opt.provenance.page_number} bbox]
              </button>
            )}
          </span>
        ))}
      </div>

      {tailEntries.length > 0 && (
        <div style={{ marginTop: "4px", paddingLeft: "12px", borderLeft: "2px solid #BFDBFE", display: "flex", flexDirection: "column", gap: "8px" }}>
          {tailEntries.map(([branchTok, tailSlots]) => (
            <div key={branchTok} style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#0071E3" }}>
                When {slot.slot_id} = <code>{branchTok}</code> → Grafted Subgrammar ({tailSlots.length} tail slots):
              </div>
              {tailSlots.map((ts) => renderSlotCard(ts, onJumpToProvenance))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function FamilyOntologyExplorerPanel(props: FamilyOntologyExplorerPanelProps) {
  const {
    workspace,
    families,
    archetypeCounts,
    selectedDetail,
    conflicts,
    loadingList,
    loadingDetail,
    morphologyFilter,
    searchQuery,
    activeSubTab,
    onChangeSubTab,
    needsAttentionOnly = false,
    familyTrace = null,
    reanalyzingFamily = false,
    onReanalyzeFamily,
    onAskSteer,
    slotPreferencesContent,
    crossSliceJoinsContent,
    proofDagContent,
    cadSimulatorContent,
    onChangeMorphologyFilter,
    onChangeSearchQuery,
    onSelectFamily,
    onJumpToProvenance,
    onDecodeModelCode,
    onEvaluateOemDuty,
  } = props;

  const [representationView, setRepresentationView] = useState<"GRAPH" | "CARDS">("GRAPH");
  const [xrayEnabled, setXrayEnabled] = useState<boolean>(false);
  const [localSubTab, setLocalSubTab] = useState<FamilyExplorerSubTab>("OVERVIEW");

  const supportsCad = familySupportsCadSimulator(selectedDetail);
  const requestedSubTab = activeSubTab ?? localSubTab;
  const currentSubTab: FamilyExplorerSubTab =
    requestedSubTab === "CAD_SIM" && !supportsCad ? "OVERVIEW" : requestedSubTab;

  function selectSubTab(next: FamilyExplorerSubTab): void {
    setLocalSubTab(next);
    onChangeSubTab?.(next);
  }

  const displayedFamilies = needsAttentionOnly
    ? families.filter((f) => f.open_conflict_count > 0 || !f.gate_g2_passed)
    : families;
  const totalCount = Object.values(archetypeCounts).reduce((acc, v) => acc + v, 0);
  const knownFamilyCodes = displayedFamilies.map((f) => f.family_code);
  const selectedFamilyTickets = selectedDetail?.conflict_tickets ?? [];
  const otherWorkspaceOpenConflicts = conflicts.filter(
    (c) =>
      c.status === "OPEN" &&
      (!selectedDetail ||
        c.family_code !== selectedDetail.family_code ||
        c.variant_partition_key !== selectedDetail.variant_partition_key)
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="family-ontology-explorer-panel">
      {/* Filter & Search Toolbar */}
      <section
        class="ap-card"
        style={{
          padding: "14px 18px",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
        }}
      >
        <div class="ap-seg" style={{ flexWrap: "wrap" }}>
          {FILTER_SEGMENTS.map((seg) => {
            const cnt = seg.id === "ALL" ? totalCount : (archetypeCounts[seg.id] ?? 0);
            const active = morphologyFilter === seg.id;
            return (
              <button
                key={seg.id}
                type="button"
                data-testid={`morphology-filter-${seg.id}`}
                class={`ap-seg-btn ap-tabular${active ? " active" : ""}`}
                onClick={() => onChangeMorphologyFilter(seg.id)}
                style={{ fontSize: "12px", padding: "5px 10px" }}
              >
                {seg.label} ({cnt})
              </button>
            );
          })}
        </div>

        <input
          type="search"
          class="ap-input"
          data-testid="compiler-family-search-input"
          value={searchQuery}
          placeholder="Search families, partner codes, or tags…"
          onInput={(e) => onChangeSearchQuery((e.target as HTMLInputElement).value)}
          style={{ width: "min(320px, 100%)", padding: "6px 12px", fontSize: "12.5px" }}
        />
      </section>

      {/* Main Split Explorer: Left Family List · Right Morphology/OEM/Gate-G2 Inspector */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(290px, 340px) minmax(0, 1fr)",
          gap: "16px",
          alignItems: "start",
        }}
      >
        {/* Left Rail: Compiled Product Families */}
        <section
          class="ap-card"
          style={{
            padding: "12px",
            maxHeight: "76vh",
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: "6px",
          }}
          data-testid="compiled-family-list"
        >
          {loadingList ? (
            <div class="ap-skeleton" style={{ height: "220px", borderRadius: "10px" }} />
          ) : displayedFamilies.length === 0 ? (
            <div style={{ padding: "26px 14px", textAlign: "center", fontSize: "12.5px", color: "#6E6E73" }}>
              {workspace && workspace.compiled_family_count === 0
                ? 'Workspace has 0 compiled families yet. Click "Run Compiler" above to drain active catalog slices.'
                : needsAttentionOnly
                  ? "All compiled families pass Gate G2 with 0 open conflicts."
                  : "No compiled families match your filter."}
            </div>
          ) : (
            displayedFamilies.map((fam) => {
              const isSelected =
                selectedDetail?.family_code === fam.family_code &&
                selectedDetail?.variant_partition_key === fam.variant_partition_key;
              const archMeta = ARCHETYPE_LABELS[fam.morphology_archetype];
              return (
                <button
                  key={`${fam.family_code}:${fam.variant_partition_key}`}
                  type="button"
                  data-testid={`family-card-${fam.family_code}`}
                  onClick={() => onSelectFamily(fam.family_code, fam.variant_partition_key)}
                  style={{
                    textAlign: "left",
                    padding: "10px 12px",
                    borderRadius: "10px",
                    border: isSelected ? "1.5px solid #0071E3" : "1px solid rgba(0,0,0,0.06)",
                    background: isSelected ? "#F0F7FF" : "#FFFFFF",
                    cursor: "pointer",
                    display: "flex",
                    flexDirection: "column",
                    gap: "5px",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
                    <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>
                      {fam.family_code}
                      {fam.variant_partition_key !== "ROOT" ? ` · ${fam.variant_partition_key}` : ""}
                    </strong>
                    <span
                      style={{
                        fontSize: "10px",
                        fontWeight: 600,
                        padding: "2px 7px",
                        borderRadius: "999px",
                        background: fam.gate_g2_passed ? "#E8F8EE" : "#FEE2E2",
                        color: fam.gate_g2_passed ? "#15803D" : "#B91C1C",
                      }}
                    >
                      {fam.gate_g2_passed_samples}/{fam.gate_g2_total_samples} G2
                    </span>
                  </div>

                  <div
                    style={{
                      fontSize: "11.5px",
                      color: "#424245",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {fam.display_title}
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: "5px", alignItems: "center" }}>
                    <span
                      style={{
                        fontSize: "10px",
                        fontWeight: 600,
                        padding: "1px 6px",
                        borderRadius: "6px",
                        background: "#F5F5F7",
                        color: "#424245",
                      }}
                    >
                      {archMeta?.short ?? fam.morphology_archetype}
                    </span>
                    {fam.oem_row_count > 0 && (
                      <span
                        style={{
                          fontSize: "10px",
                          fontWeight: 600,
                          padding: "1px 6px",
                          borderRadius: "6px",
                          background: "#EBF5FF",
                          color: "#0071E3",
                        }}
                      >
                        {fam.oem_row_count} OEM
                      </span>
                    )}
                    {fam.must_attach_barrier_count > 0 && (
                      <span
                        style={{
                          fontSize: "10px",
                          fontWeight: 700,
                          padding: "1px 6px",
                          borderRadius: "6px",
                          background: "#FEF3C7",
                          color: "#B45309",
                        }}
                      >
                        MUST_ATTACH
                      </span>
                    )}
                    {fam.open_conflict_count > 0 && (
                      <span
                        style={{
                          fontSize: "10px",
                          fontWeight: 700,
                          padding: "1px 6px",
                          borderRadius: "6px",
                          background: "#FEE2E2",
                          color: "#B91C1C",
                        }}
                      >
                        {fam.open_conflict_count} RED Conflict
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </section>

        {/* Right Detail Inspector */}
        <div style={{ display: "flex", flexDirection: "column", gap: "14px" }} data-testid="compiled-family-detail">
          {loadingDetail ? (
            <section class="ap-card" style={{ padding: "24px" }}>
              <div class="ap-skeleton" style={{ height: "260px", borderRadius: "12px" }} />
            </section>
          ) : !selectedDetail ? (
            <section class="ap-card" style={{ padding: "32px", textAlign: "center", color: "#6E6E73", fontSize: "13px" }}>
              Select a compiled product family on the left to inspect its morphology AST, partner OEM tuple matrix, 20/20 Gate G2 proof &amp; clickable PDF source box.
            </section>
          ) : (
            <>
              {/* Family Summary & Gate G2 Banner */}
              <section class="ap-card" style={{ padding: "20px 22px", display: "flex", flexDirection: "column", gap: "12px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "10px" }}>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <h2 style={{ margin: 0, fontSize: "18px", fontWeight: 600, color: "#1D1D1F" }}>
                        {selectedDetail.family_code} — {selectedDetail.display_title}
                      </h2>
                      <ReasoningSuperscript
                        familyCode={selectedDetail.family_code}
                        trace={familyTrace}
                        summaryText={selectedDetail.display_title}
                        onAskSteer={onAskSteer}
                      />
                      {onReanalyzeFamily && (
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          data-testid="family-reanalyze-guild-btn"
                          disabled={reanalyzingFamily}
                          onClick={() =>
                            onReanalyzeFamily(
                              selectedDetail.family_code,
                              selectedDetail.source_slices?.[0]?.slice_id ?? selectedDetail.family_code,
                              selectedDetail.variant_partition_key
                            )
                          }
                        >
                          {reanalyzingFamily ? "Re-Analyzing…" : "Re-Analyze w/ 6-Agent Guild"}
                        </button>
                      )}
                    </div>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "4px", display: "flex", flexWrap: "wrap", gap: "10px", alignItems: "center" }}>
                      <span>
                        <strong>Morphology:</strong>{" "}
                        {ARCHETYPE_LABELS[selectedDetail.morphology_ast.morphology_archetype]?.title ??
                          selectedDetail.morphology_ast.morphology_archetype}
                      </span>
                      <span>·</span>
                      <span>
                        <strong>Printed Prefix:</strong>{" "}
                        <code style={{ fontFamily: "var(--ap-mono)" }}>
                          {selectedDetail.morphology_ast.printed_prefix_token}
                        </code>
                      </span>
                      <span>·</span>
                      <span>
                        <strong>Authority:</strong> {humanizeAuthorityTier(selectedDetail.authority_tier)}
                      </span>
                    </div>
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                    <div class="ap-seg" style={{ padding: "2px" }}>
                      <button
                        type="button"
                        data-testid="view-mode-graph-btn"
                        class={`ap-seg-btn${representationView === "GRAPH" ? " active" : ""}`}
                        onClick={() => setRepresentationView("GRAPH")}
                        style={{ fontSize: "11.5px", padding: "3px 10px" }}
                      >
                        Graph + Spine
                      </button>
                      <button
                        type="button"
                        data-testid="view-mode-cards-btn"
                        class={`ap-seg-btn${representationView === "CARDS" ? " active" : ""}`}
                        onClick={() => setRepresentationView("CARDS")}
                        style={{ fontSize: "11.5px", padding: "3px 10px" }}
                      >
                        Flat Cards
                      </button>
                    </div>

                    <span
                      data-testid="gate-g2-status-badge"
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "5px",
                        fontSize: "11.5px",
                        fontWeight: 700,
                        padding: "5px 11px",
                        borderRadius: "999px",
                        background: selectedDetail.gate_g2_report.passed ? "#E8F8EE" : "#FEE2E2",
                        color: selectedDetail.gate_g2_report.passed ? "#15803D" : "#B91C1C",
                      }}
                    >
                      <span>
                        {selectedDetail.gate_g2_report.passed_samples}/{selectedDetail.gate_g2_report.total_samples} Gate G2 Bijective Round-Trip{" "}
                        {selectedDetail.gate_g2_report.passed ? "Passed" : "Abstained"}
                      </span>
                      <GlossarySup term="GATE_G2_BIJECTIVE_PROOF" align="right" />
                    </span>

                    {selectedDetail.morphology_ast.primary_provenance && (
                      <button
                        type="button"
                        class="ap-btn ap-btn-primary ap-btn-sm"
                        data-testid="provenance-bbox-jump-btn"
                        onClick={() =>
                          onJumpToProvenance(
                            selectedDetail.morphology_ast.primary_provenance!,
                            `${selectedDetail.family_code} Primary Brochure Source`
                          )
                        }
                      >
                        Jump to PDF [p.{selectedDetail.morphology_ast.primary_provenance.page_number} bbox]
                      </button>
                    )}
                  </div>
                </div>

                {/* 4-Warrant & Zero-History Provenance Badges (`INV-5.6` / `INV-5.4` / `C-21`) */}
                <div
                  data-testid="four-warrant-provenance-strip"
                  style={{
                    paddingTop: "10px",
                    borderTop: "1px solid rgba(0,0,0,0.06)",
                    display: "flex",
                    flexWrap: "wrap",
                    gap: "7px",
                    alignItems: "center",
                    fontSize: "11px",
                  }}
                >
                  <span style={{ fontWeight: 600, color: "#6E6E73" }}>4-Warrant Proof:</span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: selectedDetail.gate_g2_report.passed ? "#E8F8EE" : "#FEF3C7",
                      color: selectedDetail.gate_g2_report.passed ? "#15803D" : "#B45309",
                      fontWeight: 600,
                    }}
                    title="W_exact: Deterministic bijective grammar proof (AST -> ModelCode -> Parser -> AST)"
                  >
                    W_exact · {selectedDetail.gate_g2_report.passed ? "20/20 Bijective" : "Abstained"}
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: "#EBF5FF",
                      color: "#005BBF",
                      fontWeight: 600,
                    }}
                    title="W_cone: Exact base-10 Decimal pressure/temperature/SG operating envelope (0 IEEE-754 floats)"
                  >
                    W_cone · Exact Decimal Envelope
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: "#FFFBEB",
                      color: "#B45309",
                      fontWeight: 600,
                    }}
                    title="W_abstain: Wall 3 fail-closed abstention on graphic/unparsed constructs (0 fabricated SKUs)"
                  >
                    W_abstain · 0 Fabricated SKUs
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: "#F5F3FF",
                      color: "#6D28D9",
                      fontWeight: 600,
                    }}
                    title="W_prose: Every option & envelope bound to 0..10000 bps 300-DPI brochure coordinates"
                  >
                    W_prose · 300-DPI [bbox] Proof
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: "#F5F5F7",
                      color: "#424245",
                      fontWeight: 600,
                    }}
                    title="Q-SS-04 Zero-History Verification: Proven from brochures alone without requiring historical quotes"
                  >
                    Zero-History Verified · Zones 1–4 Ready
                  </span>
                </div>
              </section>

              {/* Contextual 5 Family Detail Sub-Tabs (`FR-09C-02`) */}
              <div
                class="ap-seg"
                data-testid="family-detail-subtabs"
                style={{ alignSelf: "flex-start", flexWrap: "wrap" }}
              >
                <button
                  type="button"
                  data-testid="family-subtab-overview"
                  class={`ap-seg-btn${currentSubTab === "OVERVIEW" ? " active" : ""}`}
                  onClick={() => selectSubTab("OVERVIEW")}
                >
                  Overview &amp; Slots
                </button>
                <button
                  type="button"
                  data-testid="family-subtab-slots-prefs"
                  class={`ap-seg-btn${currentSubTab === "SLOTS_PREFS" ? " active" : ""}`}
                  onClick={() => selectSubTab("SLOTS_PREFS")}
                >
                  Slot Preferences
                </button>
                <button
                  type="button"
                  data-testid="family-subtab-joins"
                  class={`ap-seg-btn${currentSubTab === "JOINS" ? " active" : ""}`}
                  onClick={() => selectSubTab("JOINS")}
                >
                  Cross-Family Joins
                </button>
                <button
                  type="button"
                  data-testid="family-subtab-proof-dag"
                  class={`ap-seg-btn${currentSubTab === "PROOF_DAG" ? " active" : ""}`}
                  onClick={() => selectSubTab("PROOF_DAG")}
                >
                  Proof DAG
                </button>
                {supportsCad && (
                  <button
                    type="button"
                    data-testid="family-subtab-cad-sim"
                    class={`ap-seg-btn${currentSubTab === "CAD_SIM" ? " active" : ""}`}
                    onClick={() => selectSubTab("CAD_SIM")}
                  >
                    CAD Simulator
                  </button>
                )}
              </div>

              {currentSubTab === "SLOTS_PREFS" ? (
                slotPreferencesContent ?? (
                  <section class="ap-card" style={{ padding: "18px", fontSize: "12.5px", color: "#6E6E73" }}>
                    No family slot preferences loaded for {selectedDetail.family_code}.
                  </section>
                )
              ) : currentSubTab === "JOINS" ? (
                crossSliceJoinsContent ?? (
                  <section class="ap-card" style={{ padding: "18px", fontSize: "12.5px", color: "#6E6E73" }}>
                    Cross-family join builder unavailable.
                  </section>
                )
              ) : currentSubTab === "PROOF_DAG" ? (
                proofDagContent ?? (
                  <section class="ap-card" style={{ padding: "18px", fontSize: "12.5px", color: "#6E6E73" }}>
                    Causal Proof DAG unavailable.
                  </section>
                )
              ) : currentSubTab === "CAD_SIM" ? (
                cadSimulatorContent ?? null
              ) : (
                <>
              {/* Option C: Interactive 3-Tense Multi-Hop SVG Graph + Railroad Branch Spine + Live Decode/OEM Strip */}
              {representationView === "GRAPH" && (
                <MorphologyAndCouplingGraph
                  detail={selectedDetail}
                  workspace={workspace}
                  knownFamilyCodes={knownFamilyCodes}
                  xrayEnabled={xrayEnabled}
                  onToggleXray={() => setXrayEnabled((v) => !v)}
                  onSelectFamily={onSelectFamily}
                  onJumpToProvenance={onJumpToProvenance}
                  onDecodeModelCode={onDecodeModelCode}
                  onEvaluateOemDuty={onEvaluateOemDuty}
                />
              )}

              {/* Partner OEM Operating Tuple Matrix (`Q-SS-03` — ALLPRONIX 0 bar_g, ATMI MUST_ATTACH) */}
              {selectedDetail.oem_tuples.length > 0 && (
                <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="oem-tuple-matrix-panel">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
                    <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                      Partner OEM Operating Tuple Matrix &amp; Safety Barriers{" "}
                      <GlossarySup term="OEM_TUPLE_MATRIX" />
                    </strong>
                    <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                      Exact Decimal bounds · 0 shared tenant slot templates
                    </span>
                  </div>

                  <div style={{ overflowX: "auto" }}>
                    <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
                      <thead>
                        <tr style={{ borderBottom: "1px solid rgba(0,0,0,0.09)", textAlign: "left", color: "#6E6E73" }}>
                          <th style={{ padding: "7px 8px" }}>OEM Model</th>
                          <th style={{ padding: "7px 8px" }}>Principle &amp; Basis</th>
                          <th style={{ padding: "7px 8px" }}>Pressure (bar_g)</th>
                          <th style={{ padding: "7px 8px" }}>Temp (°C)</th>
                          <th style={{ padding: "7px 8px" }}>SG / IP / Ex</th>
                          <th style={{ padding: "7px 8px" }}>Safety Barrier</th>
                          <th style={{ padding: "7px 8px" }}>Source</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedDetail.oem_tuples.map((row) => {
                          const isAtmosZero = row.pressure_basis_kind === "ATMOSPHERIC_VENTED_ONLY";
                          return (
                            <tr key={row.oem_row_id} style={{ borderBottom: "1px solid rgba(0,0,0,0.05)" }}>
                              <td style={{ padding: "9px 8px", fontWeight: 600, color: "#1D1D1F" }}>
                                <div>{row.oem_model_code}</div>
                                <div style={{ fontSize: "10.5px", color: "#6E6E73", fontWeight: 400 }}>
                                  {row.oem_brand_name}
                                </div>
                              </td>
                              <td style={{ padding: "9px 8px", color: "#424245" }}>
                                <div>{row.instrument_principle.replace(/_/g, " ")}</div>
                                <div style={{ fontSize: "10.5px", color: isAtmosZero ? "#0071E3" : "#6E6E73", fontWeight: 600 }}>
                                  {formatPressureBasis(row.pressure_basis_kind)}
                                </div>
                              </td>
                              <td style={{ padding: "9px 8px", fontFamily: "var(--ap-mono)" }} data-testid={`oem-pressure-${row.oem_model_code}`}>
                                {isAtmosZero ? (
                                  <span
                                    style={{
                                      padding: "2px 7px",
                                      borderRadius: "6px",
                                      background: "#EBF5FF",
                                      color: "#0071E3",
                                      fontWeight: 700,
                                    }}
                                  >
                                    0 bar_g (Atmospheric)
                                  </span>
                                ) : (
                                  `${row.p_min_bar_g} .. ${row.p_max_bar_g} bar_g`
                                )}
                              </td>
                              <td style={{ padding: "9px 8px", fontFamily: "var(--ap-mono)" }}>
                                {row.t_min_c} .. {row.t_max_c} °C
                              </td>
                              <td style={{ padding: "9px 8px", color: "#424245" }}>
                                {row.sg_min ? `SG ${row.sg_min}–${row.sg_max} · ` : ""}
                                {row.ingress_protection ?? "—"}
                                {row.ex_temperature_class ? ` · ${row.ex_temperature_class}` : ""}
                              </td>
                              <td style={{ padding: "9px 8px" }}>
                                {row.barrier_couplings.length === 0 ? (
                                  <span style={{ color: "#86868B" }}>Direct</span>
                                ) : (
                                  row.barrier_couplings.map((bc) => (
                                    <span
                                      key={bc.companion_device_code}
                                      data-testid="must-attach-barrier-badge"
                                      title={bc.safety_rationale}
                                      style={{
                                        display: "inline-flex",
                                        alignItems: "center",
                                        gap: "4px",
                                        padding: "3px 8px",
                                        borderRadius: "999px",
                                        background: "#FEF3C7",
                                        color: "#B45309",
                                        fontWeight: 700,
                                        fontSize: "10.5px",
                                      }}
                                    >
                                      <span>
                                        {bc.coupling_disposition}: {bc.companion_display_name} ({bc.companion_device_code})
                                      </span>
                                      <GlossarySup term="MUST_ATTACH_BARRIER" align="right" />
                                    </span>
                                  ))
                                )}
                              </td>
                              <td style={{ padding: "9px 8px" }}>
                                {row.provenance && (
                                  <button
                                    type="button"
                                    class="ap-btn ap-btn-ghost ap-btn-sm"
                                    onClick={() => onJumpToProvenance(row.provenance!, `OEM ${row.oem_model_code}`)}
                                    style={{ fontSize: "11px", padding: "3px 8px" }}
                                  >
                                    [p.{row.provenance.page_number} bbox]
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

              {/* Morphology AST Structure (`M1..M6`) */}
              <section class="ap-card" style={{ padding: "18px 22px", display: "flex", flexDirection: "column", gap: "12px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                    Compiled Ordering Grammar &amp; Morphology Structure
                  </strong>
                  <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px", color: "#6E6E73" }}>
                    AST SHA-256: {selectedDetail.morphology_ast.ast_sha256.slice(0, 14)}…
                  </code>
                </div>

                {representationView === "CARDS" && selectedDetail.morphology_ast.slots.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                    {selectedDetail.morphology_ast.slots.map((s) => renderSlotCard(s, onJumpToProvenance))}
                  </div>
                )}

                {representationView === "CARDS" && selectedDetail.morphology_ast.peer_slots.length > 0 && (
                  <div style={{ paddingTop: "8px", borderTop: "1px dashed rgba(0,0,0,0.12)", display: "flex", flexDirection: "column", gap: "8px" }}>
                    <div style={{ fontSize: "12.5px", fontWeight: 600, color: "#0071E3" }}>
                      Coupled Peer Assembly ({selectedDetail.morphology_ast.coupled_join_operator.trim()}{" "}
                      {selectedDetail.morphology_ast.peer_family_code}):
                    </div>
                    {selectedDetail.morphology_ast.peer_slots.map((ps) => renderSlotCard(ps, onJumpToProvenance))}
                  </div>
                )}

                {representationView === "GRAPH" && selectedDetail.morphology_ast.slots.length > 0 && (
                  <div style={{ fontSize: "12px", color: "#6E6E73" }}>
                    Showing compact interactive railroad spine above ({selectedDetail.morphology_ast.slots.length} root slot(s)). Switch to{" "}
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      onClick={() => setRepresentationView("CARDS")}
                      style={{ padding: "1px 7px", fontSize: "11px" }}
                    >
                      Flat Cards
                    </button>{" "}
                    anytime to view all expanded slot cards simultaneously.
                  </div>
                )}

                {selectedDetail.morphology_ast.discrete_skus.length > 0 && (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }} data-testid="discrete-sku-grid">
                    {selectedDetail.morphology_ast.discrete_skus.map((sku) => (
                      <div
                        key={sku.sku_code}
                        style={{
                          padding: "12px 14px",
                          borderRadius: "12px",
                          background: "#FBFBFD",
                          border: "1px solid rgba(0,0,0,0.08)",
                          display: "flex",
                          flexDirection: "column",
                          gap: "6px",
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <code style={{ fontFamily: "var(--ap-mono)", fontSize: "13px", fontWeight: 700, color: "#0071E3" }}>
                            {sku.sku_code}
                          </code>
                          {sku.provenance && (
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              onClick={() => onJumpToProvenance(sku.provenance!, `SKU ${sku.sku_code}`)}
                              style={{ fontSize: "10.5px", padding: "2px 7px" }}
                            >
                              [p.{sku.provenance.page_number} bbox]
                            </button>
                          )}
                        </div>
                        <div style={{ fontSize: "12px", color: "#424245", lineHeight: 1.4 }}>{sku.description}</div>
                      </div>
                    ))}
                  </div>
                )}

                {selectedDetail.morphology_ast.eto_fields.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: "8px" }} data-testid="eto-questionnaire-list">
                    {selectedDetail.morphology_ast.eto_fields.map((ef) => (
                      <div
                        key={ef.field_id}
                        style={{
                          padding: "11px 14px",
                          borderRadius: "10px",
                          background: "#FBFBFD",
                          border: "1px solid rgba(0,0,0,0.07)",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          flexWrap: "wrap",
                          gap: "8px",
                        }}
                      >
                        <div>
                          <strong style={{ fontSize: "12.5px", color: "#1D1D1F" }}>{ef.question_label}</strong>
                          <div style={{ fontSize: "11px", color: "#6E6E73" }}>
                            Parameter key: <code>{ef.field_id}</code> ({ef.mandatory ? "Mandatory" : "Optional"})
                          </div>
                        </div>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "5px" }}>
                          {ef.allowed_values.map((v) => (
                            <code
                              key={v}
                              style={{
                                fontFamily: "var(--ap-mono)",
                                fontSize: "11px",
                                padding: "3px 7px",
                                borderRadius: "6px",
                                background: "#FFFFFF",
                                border: "1px solid rgba(0,0,0,0.08)",
                              }}
                            >
                              {v}
                            </code>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Reconciliation Conflict Tickets (`Q-SS-02` — Family-Scoped + Amber vs Red + Plain English) */}
              {selectedFamilyTickets.length > 0 && (
                <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="compiler-conflict-tickets-panel">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
                    <strong
                      style={{
                        fontSize: "13.5px",
                        color: selectedFamilyTickets.some((t) => t.severity === "RED_BLOCKING") ? "#B91C1C" : "#B45309",
                      }}
                    >
                      {selectedDetail.family_code} Reconciliation Tickets ({selectedFamilyTickets.length}){" "}
                      <GlossarySup term="SEMILATTICE_REDUCER" />
                    </strong>
                    <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                      Conservative safety floor held until Steward resolution
                    </span>
                  </div>
                  {selectedFamilyTickets.map((tk) => {
                    const isAmber = tk.severity === "AMBER_ADVISORY";
                    return (
                      <div
                        key={tk.ticket_id}
                        style={{
                          padding: "11px 13px",
                          borderRadius: "10px",
                          background: isAmber ? "#FFFBEB" : "#FEF2F2",
                          border: `1px solid ${isAmber ? "#FCD34D" : "#FCA5A5"}`,
                          fontSize: "12px",
                          marginBottom: "6px",
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            gap: "8px",
                            fontWeight: 600,
                            color: isAmber ? "#92400E" : "#991B1B",
                          }}
                        >
                          <span>
                            {tk.family_code} · {tk.authority_domain}.{tk.field_key} ({tk.conflict_code})
                          </span>
                          <span>
                            {isAmber ? "AMBER ADVISORY" : "RED BLOCKING"} · {tk.status}
                          </span>
                        </div>
                        <div style={{ marginTop: "4px", color: isAmber ? "#78350F" : "#7F1D1D" }}>
                          {formatConservativeFloorPlainEnglish(tk.conservative_floor_value)} ({tk.competing_claims.length} brochure claim(s)).
                        </div>
                      </div>
                    );
                  })}
                </section>
              )}

              {otherWorkspaceOpenConflicts.length > 0 && (
                <details class="ap-details" data-testid="workspace-wide-conflicts-drawer">
                  <summary>
                    <span>
                      Other Families&apos; Open Workspace Conflicts ({otherWorkspaceOpenConflicts.length}) — {selectedDetail.family_code} has{" "}
                      {selectedFamilyTickets.filter((t) => t.status === "OPEN").length} open ticket(s)
                    </span>
                    <span class="ap-chevron" style={{ color: "#6E6E73" }}>
                      <ChevronRightIcon size={14} />
                    </span>
                  </summary>
                  <div style={{ marginTop: "10px", paddingTop: "10px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", flexDirection: "column", gap: "6px" }}>
                    {otherWorkspaceOpenConflicts.map((tk) => {
                      const isAmber = tk.severity === "AMBER_ADVISORY";
                      return (
                        <div
                          key={tk.ticket_id}
                          style={{
                            padding: "9px 12px",
                            borderRadius: "8px",
                            background: isAmber ? "#FFFBEB" : "#FEF2F2",
                            border: `1px solid ${isAmber ? "#FDE68A" : "#FECACA"}`,
                            fontSize: "11.5px",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "10px",
                            flexWrap: "wrap",
                          }}
                        >
                          <div style={{ color: isAmber ? "#92400E" : "#991B1B" }}>
                            <strong>{tk.family_code}</strong>
                            {tk.variant_partition_key !== "ROOT" ? ` · ${tk.variant_partition_key}` : ""} —{" "}
                            {formatConservativeFloorPlainEnglish(tk.conservative_floor_value)}
                          </div>
                          <button
                            type="button"
                            class="ap-btn ap-btn-ghost ap-btn-sm"
                            onClick={() => onSelectFamily(tk.family_code, tk.variant_partition_key)}
                            style={{ fontSize: "11px", padding: "2px 8px" }}
                          >
                            Inspect {tk.family_code} ›
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </details>
              )}

              {/* Collapsible 20/20 Gate G2 Bijective Witness Drawer & Dependency Edges */}
              <details class="ap-details" data-testid="gate-g2-witness-drawer">
                <summary>
                  <span>
                    20/20 Gate G2 Bijective Round-Trip Witnesses &amp; Reverse-Closure Edges (
                    {selectedDetail.dependency_edges.length})
                  </span>
                  <span class="ap-chevron" style={{ color: "#6E6E73" }}>
                    <ChevronRightIcon size={14} />
                  </span>
                </summary>
                <div style={{ marginTop: "12px", paddingTop: "12px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", flexDirection: "column", gap: "10px" }}>
                  {selectedDetail.dependency_edges.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                      {selectedDetail.dependency_edges.map((ed) => (
                        <span
                          key={`${ed.from_family_code}-${ed.to_family_code}-${ed.dependency_kind}`}
                          title={ed.rationale}
                          style={{
                            fontSize: "11px",
                            padding: "3px 9px",
                            borderRadius: "999px",
                            background: "#F5F5F7",
                            color: "#424245",
                          }}
                        >
                          <strong>{ed.from_family_code}</strong> → <strong>{ed.to_family_code}</strong> ({ed.dependency_kind})
                        </span>
                      ))}
                    </div>
                  )}

                  <div style={{ maxHeight: "220px", overflowY: "auto", fontSize: "11.5px", fontFamily: "var(--ap-mono)" }}>
                    {selectedDetail.gate_g2_report.samples.map((w) => (
                      <div
                        key={w.sample_index}
                        style={{
                          padding: "4px 6px",
                          borderBottom: "1px solid rgba(0,0,0,0.04)",
                          display: "flex",
                          justifyContent: "space-between",
                          gap: "10px",
                        }}
                      >
                        <span>
                          #{String(w.sample_index).padStart(2, "0")} · {w.encoded_representation}
                        </span>
                        <span style={{ color: w.matched ? "#15803D" : "#B91C1C", fontWeight: 700 }}>
                          {w.matched ? "AST == Parsed ✓" : "MISMATCH ✕"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </details>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

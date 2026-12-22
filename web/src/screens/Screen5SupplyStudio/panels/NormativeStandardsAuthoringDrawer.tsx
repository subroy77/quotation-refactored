/**
 * Props-Pure UI-Native Stratum-Beta Standards Authoring Studio Drawer
 * (`web/src/screens/Screen5SupplyStudio/panels/NormativeStandardsAuthoringDrawer.tsx` — `FR-07 § 3.2`).
 *
 * Dual-Path Authoring into Ring-2 Symbolic Standards Prover & 2-Touch PG16/WORM Release Seal:
 * - Path 1: Zero-LLM Structured Table + CSV/TSV Paste Editor (`₹0` Token Cost) across
 *   Flange Drillings, P-T Derating Curves, Process Fluids & Buoyancy, and Wetted Materials & Corrosion.
 * - Path 2: Reference PDF `[bbox]` Sheet Importer -> System 2 Symbolic Prover.
 * - Symbolic Prover Status & Red Safety Relaxation Warning justification guard ->
 *   What-If Sandbox Preview -> 2-Touch `Countersign & Seal Standards Pack`.
 *
 * Strictly props-pure (zero network client imports, zero direct HTTP calls, zero Web Storage, zero raw HTML).
 */

import { useState } from "preact/hooks";
import { AlertIcon, CheckCircleIcon } from "../../../components/AppleIcons";
import type {
  AvailableVerticalPackDescriptorDto,
  NormativeFlangeDrillingDeltaRowDto,
  NormativeFluidProfileDeltaRowDto,
  NormativeMaterialDeltaRowDto,
  NormativePackDraftDto,
  NormativePtCurveDeltaRowDto,
  NormativeReferenceSheetImportResultDto,
  NormativeSymbolicProofReceiptDto,
  SafetyWhatIfResponseDto,
} from "../../../types/api";

export type StandardsDomainTabId = "FLANGES" | "PT_CURVES" | "FLUIDS" | "MATERIALS";
export type StandardsAuthoringPathId = "STRUCTURED_OR_CSV" | "REFERENCE_PDF_BBOX";

export interface NormativeStandardsAuthoringDrawerProps {
  readonly open: boolean;
  readonly availablePacks: readonly AvailableVerticalPackDescriptorDto[];
  readonly drafts: readonly NormativePackDraftDto[];
  readonly canStewardAuthor: boolean;
  readonly canSafetyApprove: boolean;
  readonly currentPrincipalOid: string | null;
  readonly busy: boolean;
  readonly lastProofReceipt: NormativeSymbolicProofReceiptDto | null;
  readonly onClose: () => void;
  readonly onProveAndStageDraft: (params: {
    readonly draft_id?: string | null;
    readonly vertical_slug: string;
    readonly base_pack_semver: string;
    readonly target_pack_semver: string;
    readonly flange_drillings_delta: readonly NormativeFlangeDrillingDeltaRowDto[];
    readonly pt_curves_delta: readonly NormativePtCurveDeltaRowDto[];
    readonly fluid_profiles_delta: readonly NormativeFluidProfileDeltaRowDto[];
    readonly materials_and_corrosion_delta: {
      readonly materials: readonly NormativeMaterialDeltaRowDto[];
    };
    readonly csv_table_kind?: StandardsDomainTabId | null;
    readonly csv_or_tsv_text?: string | null;
    readonly bibliographic_citation: string;
    readonly source_anchor_sha256?: string | null;
    readonly source_bbox_json?: {
      readonly page_number: number;
      readonly x0_bps: number;
      readonly y0_bps: number;
      readonly x1_bps: number;
      readonly y1_bps: number;
    } | null;
    readonly safety_relaxation_justification?: string | null;
  }) => Promise<void>;
  readonly onImportReferenceSheet: (params: {
    readonly vertical_slug: string;
    readonly table_domain: StandardsDomainTabId;
    readonly extracted_markdown_or_text: string;
    readonly bibliographic_citation: string;
    readonly page_number: number;
    readonly bbox_bps: {
      readonly x0_bps: number;
      readonly y0_bps: number;
      readonly x1_bps: number;
      readonly y1_bps: number;
    };
  }) => Promise<NormativeReferenceSheetImportResultDto | null>;
  readonly onEvaluateWhatIfPreview: (payload: Record<string, unknown>) => Promise<SafetyWhatIfResponseDto>;
  readonly onSealStagedDraft: (params: {
    readonly draftId: string;
    readonly safetyRelaxationJustification: string | null;
  }) => Promise<void>;
}

function suggestNextMinorSemver(baseSemver: string): string {
  const parts = baseSemver.trim().split(".");
  const major = Number.parseInt(parts[0] ?? "1", 10);
  const minor = Number.parseInt(parts[1] ?? "0", 10);
  if (!Number.isFinite(major) || !Number.isFinite(minor)) {
    return "1.1.0";
  }
  return `${major}.${minor + 1}.0`;
}

function splitDelimitedLine(line: string): string[] {
  const sep = line.includes("\t") ? "\t" : ",";
  return line.split(sep).map((cell) => cell.trim());
}

export function NormativeStandardsAuthoringDrawer(props: NormativeStandardsAuthoringDrawerProps) {
  const {
    open,
    availablePacks,
    drafts,
    canStewardAuthor,
    canSafetyApprove,
    currentPrincipalOid,
    busy,
    lastProofReceipt,
    onClose,
    onProveAndStageDraft,
    onImportReferenceSheet,
    onEvaluateWhatIfPreview,
    onSealStagedDraft,
  } = props;

  const defaultPack = availablePacks[0] ?? {
    pack_code: "process_instrumentation",
    pack_version: "1.0.0",
    display_name: "Process Instrumentation",
  };

  const [selectedPackKey, setSelectedPackKey] = useState<string>(
    `${defaultPack.pack_code}@${defaultPack.pack_version}`
  );
  const [targetSemver, setTargetSemver] = useState<string>(() =>
    suggestNextMinorSemver(defaultPack.pack_version)
  );
  const [primaryCitation, setPrimaryCitation] = useState<string>(
    "ASME B16.5-2020 Pipe Flanges and Flanged Fittings"
  );
  const [pathMode, setPathMode] = useState<StandardsAuthoringPathId>("STRUCTURED_OR_CSV");
  const [domainTab, setDomainTab] = useState<StandardsDomainTabId>("FLANGES");

  // Accumulated Delta Buffers (Exact Decimal Strings — 0 float arithmetic!)
  const [flangeRows, setFlangeRows] = useState<NormativeFlangeDrillingDeltaRowDto[]>([]);
  const [ptCurveRows, setPtCurveRows] = useState<NormativePtCurveDeltaRowDto[]>([]);
  const [fluidRows, setFluidRows] = useState<NormativeFluidProfileDeltaRowDto[]>([]);
  const [materialRows, setMaterialRows] = useState<NormativeMaterialDeltaRowDto[]>([]);

  // Structured Form Inputs: Flanges
  const [flStd, setFlStd] = useState("ASME_B16_5");
  const [flLabel, setFlLabel] = useState('3/4" (DN20)');
  const [flDn, setFlDn] = useState("20");
  const [flClass, setFlClass] = useState("CLASS_300");
  const [flFacing, setFlFacing] = useState("RF");
  const [flOd, setFlOd] = useState("117.0");
  const [flPcd, setFlPcd] = useState("82.5");
  const [flBolts, setFlBolts] = useState("4");
  const [flHoleDia, setFlHoleDia] = useState("19.0");
  const [flThick, setFlThick] = useState("15.8");

  // Structured Form Inputs: P-T Curve
  const [ptStd, setPtStd] = useState("ASME_B16_5");
  const [ptClass, setPtClass] = useState("CLASS_300");
  const [ptGroup, setPtGroup] = useState("GR_2_2_SS316");
  const [ptDivisor, setPtDivisor] = useState("1.500");
  const [ptKnotsText, setPtKnotsText] = useState("20:49.6, 100:42.2, 200:35.7, 300:31.6");

  // Structured Form Inputs: Fluid
  const [fdKey, setFdKey] = useState("LPG");
  const [fdRegime, setFdRegime] = useState("F1_PURE_KNOWN");
  const [fdAliasesCsv, setFdAliasesCsv] = useState("liquefied petroleum gas, propane-butane");
  const [fdMinSg, setFdMinSg] = useState("0.50");
  const [fdAmbientAllowed, setFdAmbientAllowed] = useState(true);

  // Structured Form Inputs: Material & Corrosion
  const [mtId, setMtId] = useState("MONEL_400");
  const [mtClass, setMtClass] = useState("EXOTIC_ALLOY");
  const [mtMinTemp, setMtMinTemp] = useState("-40");
  const [mtMaxTemp, setMtMaxTemp] = useState("425");
  const [mtMaxPress, setMtMaxPress] = useState("100.0");
  const [mtSpecies, setMtSpecies] = useState("SEAWATER");
  const [mtConc, setMtConc] = useState("100");
  const [mtBandTemp, setMtBandTemp] = useState("90");
  const [mtVerdict, setMtVerdict] = useState("COMPATIBLE_PASS");

  // CSV / TSV Quick Paste
  const [csvText, setCsvText] = useState("");
  const [csvParseStatus, setCsvParseStatus] = useState<string | null>(null);

  // Path 2: Reference PDF `[bbox]` Sheet Importer
  const [refSheetText, setRefSheetText] = useState("");
  const [refPageNumber, setRefPageNumber] = useState("1");
  const [refX0Bps, setRefX0Bps] = useState("800");
  const [refY0Bps, setRefY0Bps] = useState("1200");
  const [refX1Bps, setRefX1Bps] = useState("9200");
  const [refY1Bps, setRefY1Bps] = useState("8800");
  const [sourceAnchorSha256, setSourceAnchorSha256] = useState<string | null>(null);

  // Safety Relaxation Justification & What-If Preview
  const [relaxationJustification, setRelaxationJustification] = useState("");
  const [whatIfPreviewResult, setWhatIfPreviewResult] = useState<SafetyWhatIfResponseDto | null>(null);
  const [whatIfPreviewBusy, setWhatIfPreviewBusy] = useState(false);

  if (!open) {
    return null;
  }

  const [verticalSlugRaw, baseSemverRaw] = selectedPackKey.split("@");
  const verticalSlug = (verticalSlugRaw || defaultPack.pack_code).trim();
  const baseSemver = (baseSemverRaw || defaultPack.pack_version).trim();

  function handleParseCsvRows(): void {
    const lines = csvText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0 && !l.startsWith("#"));
    if (lines.length === 0) {
      setCsvParseStatus("Paste one or more comma- or tab-separated rows first.");
      return;
    }

    if (domainTab === "FLANGES") {
      const parsed: NormativeFlangeDrillingDeltaRowDto[] = [];
      // A DN or bolt count that is not a plain whole number is rejected, with its row number.
      // Substituting a default (DN 15, 4 bolts) would stage a row nobody typed.
      const rejectedRowNumbers: number[] = [];
      const parseWholeNumber = (raw: string | undefined, min: number): number | null => {
        const text = (raw ?? "").trim();
        if (!/^\d{1,5}$/.test(text)) {
          return null;
        }
        const value = Number(text);
        return value >= min ? value : null;
      };
      for (const [lineIdx, line] of lines.entries()) {
        const cols = splitDelimitedLine(line);
        if (cols[0]?.toLowerCase() === "standard") {
          continue;
        }
        const nominalDn = parseWholeNumber(cols[2], 1);
        const boltCount = parseWholeNumber(cols[7], 4);
        if (cols.length < 10 || nominalDn === null || boltCount === null) {
          rejectedRowNumbers.push(lineIdx + 1);
          continue;
        }
        parsed.push({
          standard_code: cols[0]!,
          nominal_label: cols[1]!,
          nominal_dn: nominalDn,
          rating_class: cols[3]!,
          facing: cols[4]!,
          flange_od_mm: cols[5]!,
          pcd_mm: cols[6]!,
          bolt_count: boltCount,
          bolt_hole_dia_mm: cols[8]!,
          flange_thickness_mm: cols[9]!,
          bibliographic_citation: cols[10] || primaryCitation.trim(),
        });
      }
      setFlangeRows((prev) => [...prev, ...parsed]);
      setCsvParseStatus(
        rejectedRowNumbers.length > 0
          ? `Appended ${parsed.length} flange drilling row(s). Rejected row(s) ${rejectedRowNumbers.join(", ")}: ` +
              "each needs 10 columns, a whole-number DN and a whole-number bolt count of 4 or more."
          : `Appended ${parsed.length} flange drilling row(s) from tabular paste.`
      );
    } else if (domainTab === "FLUIDS") {
      const parsed: NormativeFluidProfileDeltaRowDto[] = [];
      for (const line of lines) {
        const cols = splitDelimitedLine(line);
        if (cols.length < 4 || cols[0]?.toLowerCase() === "fluid_key") {
          continue;
        }
        parsed.push({
          fluid_key: cols[0]!.toUpperCase(),
          epistemic_regime: cols[1] || "F1_PURE_KNOWN",
          aliases: (cols[2] || "")
            .split("|")
            .map((a) => a.trim())
            .filter(Boolean),
          min_sg: cols[3]!,
          allows_ambient_default: (cols[4] ?? "true").toLowerCase() !== "false",
          bibliographic_citation: cols[5] || primaryCitation.trim(),
        });
      }
      setFluidRows((prev) => [...prev, ...parsed]);
      setCsvParseStatus(`Appended ${parsed.length} fluid buoyancy row(s) from tabular paste.`);
    } else if (domainTab === "PT_CURVES") {
      const parsed: NormativePtCurveDeltaRowDto[] = [];
      for (const line of lines) {
        const cols = splitDelimitedLine(line);
        if (cols.length < 5 || cols[0]?.toLowerCase() === "standard") {
          continue;
        }
        const knots = cols[4]!
          .split("|")
          .map((pair) => pair.trim().split(":"))
          .filter((kv) => kv.length === 2)
          .map(([t, p]) => ({ temp_c: t!.trim(), max_pressure_bar: p!.trim() }));
        parsed.push({
          standard_code: cols[0]!,
          rating_class: cols[1]!,
          material_group: cols[2]!,
          min_hydrotest_divisor: cols[3]!,
          knots,
          bibliographic_citation: cols[5] || primaryCitation.trim(),
        });
      }
      setPtCurveRows((prev) => [...prev, ...parsed]);
      setCsvParseStatus(`Appended ${parsed.length} P-T derating curve(s) from tabular paste.`);
    } else {
      const parsed: NormativeMaterialDeltaRowDto[] = [];
      for (const line of lines) {
        const cols = splitDelimitedLine(line);
        if (cols.length < 5 || cols[0]?.toLowerCase() === "material_id") {
          continue;
        }
        parsed.push({
          material_id: cols[0]!.toUpperCase(),
          structural_class: cols[1]!,
          min_temp_c: cols[2]!,
          max_temp_c: cols[3]!,
          max_pressure_bar: cols[4]!,
          isocorrosion_bands:
            cols.length >= 9
              ? [
                  {
                    species_id: cols[5]!.toUpperCase(),
                    max_conc_pct: cols[6]!,
                    max_temp_c: cols[7]!,
                    verdict: cols[8]!,
                  },
                ]
              : [],
          bibliographic_citation: cols[9] || primaryCitation.trim(),
        });
      }
      setMaterialRows((prev) => [...prev, ...parsed]);
      setCsvParseStatus(`Appended ${parsed.length} wetted material row(s) from tabular paste.`);
    }
    setCsvText("");
  }

  const stagedReadyDrafts = drafts.filter(
    (d) => d.draft_status === "PROVEN_READY_FOR_PEER" || d.draft_status === "DRAFT_PENDING_PROOF"
  );

  const anyRelaxationWarning =
    Boolean(lastProofReceipt?.has_safety_relaxation_warning) ||
    stagedReadyDrafts.some((d) => d.has_safety_relaxation_warning);

  const totalStagedRows =
    flangeRows.length + ptCurveRows.length + fluidRows.length + materialRows.length;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Author Industry Standards Pack Update"
      class="ap-sheet-backdrop"
      data-testid="normative-standards-authoring-drawer"
      onClick={onClose}
      style={{ zIndex: 94 }}
    >
      <div
        class="ap-ql-sheet"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "min(1120px, 96vw)",
          maxHeight: "92vh",
          padding: "22px 24px",
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: "16px",
          background: "#FFFFFF",
        }}
      >
        {/* Top Header */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: "12px",
            paddingBottom: "12px",
            borderBottom: "1px solid rgba(0,0,0,0.07)",
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: "18px", fontWeight: 600, color: "#1D1D1F" }}>
              Standards Authoring Studio (Stratum-β · Zero-Redeploy Release)
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Author or import cited engineering tables, run deterministic physics &amp; monotonicity proofs, and
              2-Touch seal a tenant-isolated release in PostgreSQL + WORM Blob.
            </p>
          </div>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onClose}>
            Close
          </button>
        </div>

        {/* Target Pack, Semver & Primary Bibliographic Citation */}
        <div
          class="ap-card"
          style={{
            padding: "14px 16px",
            background: "#F5F5F7",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
            gap: "12px",
            alignItems: "end",
          }}
        >
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span style={{ fontWeight: 600, color: "#424245" }}>Base Standards Pack</span>
            <select
              aria-label="Base normative pack"
              data-testid="authoring-base-pack-select"
              class="ap-select"
              value={selectedPackKey}
              onChange={(e) => {
                const val = (e.target as HTMLSelectElement).value;
                setSelectedPackKey(val);
                const ver = val.split("@")[1] ?? "1.0.0";
                setTargetSemver(suggestNextMinorSemver(ver));
              }}
              style={{ background: "#FFFFFF" }}
            >
              {(availablePacks.length > 0 ? availablePacks : [defaultPack]).map((pk) => {
                const key = `${pk.pack_code}@${pk.pack_version}`;
                return (
                  <option key={key} value={key}>
                    {pk.display_name || pk.pack_code} ({pk.pack_code} @ {pk.pack_version})
                  </option>
                );
              })}
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
            <span style={{ fontWeight: 600, color: "#424245" }}>Target Release Version</span>
            <input
              type="text"
              data-testid="authoring-target-semver-input"
              class="ap-input ap-tabular"
              value={targetSemver}
              onInput={(e) => setTargetSemver((e.target as HTMLInputElement).value)}
              style={{ background: "#FFFFFF" }}
            />
          </label>

          <label
            style={{
              gridColumn: "span 2",
              display: "flex",
              flexDirection: "column",
              gap: "4px",
              fontSize: "12px",
            }}
          >
            <span style={{ fontWeight: 600, color: "#424245" }}>
              Primary Standard Bibliographic Citation (Mandatory)
            </span>
            <input
              type="text"
              data-testid="authoring-primary-citation-input"
              class="ap-input"
              placeholder="Standard code, edition, and table clause…"
              value={primaryCitation}
              onInput={(e) => setPrimaryCitation((e.target as HTMLInputElement).value)}
              style={{ background: "#FFFFFF" }}
            />
          </label>
        </div>

        {/* Input Path & Domain Table Switchers */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <div class="ap-seg" data-testid="standards-authoring-path-switcher">
            <button
              type="button"
              data-testid="authoring-path-structured-btn"
              class={`ap-seg-btn${pathMode === "STRUCTURED_OR_CSV" ? " active" : ""}`}
              onClick={() => setPathMode("STRUCTURED_OR_CSV")}
            >
              Path 1 · Structured Table &amp; CSV/TSV Paste (₹0)
            </button>
            <button
              type="button"
              data-testid="authoring-path-pdf-bbox-btn"
              class={`ap-seg-btn${pathMode === "REFERENCE_PDF_BBOX" ? " active" : ""}`}
              onClick={() => setPathMode("REFERENCE_PDF_BBOX")}
            >
              Path 2 · Reference PDF [bbox] Sheet Importer
            </button>
          </div>

          <div class="ap-seg">
            {(
              [
                ["FLANGES", `Flanges (${flangeRows.length})`],
                ["PT_CURVES", `P-T Curves (${ptCurveRows.length})`],
                ["FLUIDS", `Fluids & Buoyancy (${fluidRows.length})`],
                ["MATERIALS", `Materials & Corrosion (${materialRows.length})`],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                data-testid={`authoring-domain-tab-${id.toLowerCase()}`}
                class={`ap-seg-btn${domainTab === id ? " active" : ""}`}
                onClick={() => setDomainTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {pathMode === "STRUCTURED_OR_CSV" ? (
          <div class="ap-card" style={{ padding: "18px", display: "flex", flexDirection: "column", gap: "14px" }}>
            {domainTab === "FLANGES" && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(135px, 1fr))", gap: "8px", alignItems: "end" }}>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Standard</span>
                  <select class="ap-select" value={flStd} onChange={(e) => setFlStd((e.target as HTMLSelectElement).value)}>
                    <option value="ASME_B16_5">ASME B16.5</option>
                    <option value="EN_1092_1">EN 1092-1</option>
                  </select>
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>NPS / DN Label</span>
                  <input type="text" class="ap-input" value={flLabel} onInput={(e) => setFlLabel((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Nominal DN</span>
                  <input type="number" class="ap-input ap-tabular" value={flDn} onInput={(e) => setFlDn((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Class / PN</span>
                  <input type="text" class="ap-input" value={flClass} onInput={(e) => setFlClass((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Facing</span>
                  <select class="ap-select" value={flFacing} onChange={(e) => setFlFacing((e.target as HTMLSelectElement).value)}>
                    <option value="RF">RF (Raised Face)</option>
                    <option value="RTJ">RTJ (Ring Joint)</option>
                    <option value="FF">FF (Flat Face)</option>
                  </select>
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>OD (mm)</span>
                  <input type="text" class="ap-input ap-tabular" value={flOd} onInput={(e) => setFlOd((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>PCD (mm)</span>
                  <input type="text" class="ap-input ap-tabular" value={flPcd} onInput={(e) => setFlPcd((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Bolts (&ge; 4)</span>
                  <input type="number" min={4} class="ap-input ap-tabular" value={flBolts} onInput={(e) => setFlBolts((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Hole Dia (mm)</span>
                  <input type="text" class="ap-input ap-tabular" value={flHoleDia} onInput={(e) => setFlHoleDia((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Thickness (mm)</span>
                  <input type="text" class="ap-input ap-tabular" value={flThick} onInput={(e) => setFlThick((e.target as HTMLInputElement).value)} />
                </label>
                <button
                  type="button"
                  data-testid="add-flange-row-btn"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  disabled={!canStewardAuthor || !primaryCitation.trim()}
                  onClick={() => {
                    setFlangeRows((prev) => [
                      ...prev,
                      {
                        standard_code: flStd,
                        nominal_label: flLabel.trim(),
                        nominal_dn: Math.max(1, Math.trunc(Number(flDn) || 20)),
                        rating_class: flClass.trim(),
                        facing: flFacing,
                        flange_od_mm: flOd.trim(),
                        pcd_mm: flPcd.trim(),
                        bolt_count: Math.max(4, Math.trunc(Number(flBolts) || 4)),
                        bolt_hole_dia_mm: flHoleDia.trim(),
                        flange_thickness_mm: flThick.trim(),
                        bibliographic_citation: primaryCitation.trim(),
                      },
                    ]);
                  }}
                >
                  + Add Flange Row
                </button>
              </div>
            )}

            {domainTab === "PT_CURVES" && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "8px", alignItems: "end" }}>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Standard</span>
                  <select class="ap-select" value={ptStd} onChange={(e) => setPtStd((e.target as HTMLSelectElement).value)}>
                    <option value="ASME_B16_5">ASME B16.5</option>
                    <option value="EN_1092_1">EN 1092-1</option>
                  </select>
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Rating Class</span>
                  <input type="text" class="ap-input" value={ptClass} onInput={(e) => setPtClass((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Material Group</span>
                  <input type="text" class="ap-input" value={ptGroup} onInput={(e) => setPtGroup((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Min Hydrotest Divisor (&ge; 1.500)</span>
                  <input type="text" class="ap-input ap-tabular" value={ptDivisor} onInput={(e) => setPtDivisor((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ gridColumn: "1 / -1", fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Monotone Temp (°C) : Max Pressure (bar) Knots</span>
                  <input
                    type="text"
                    class="ap-input ap-tabular"
                    value={ptKnotsText}
                    onInput={(e) => setPtKnotsText((e.target as HTMLInputElement).value)}
                  />
                </label>
                <button
                  type="button"
                  data-testid="add-pt-curve-row-btn"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  disabled={!canStewardAuthor || !primaryCitation.trim()}
                  onClick={() => {
                    const knots = ptKnotsText
                      .split(",")
                      .map((p) => p.trim().split(":"))
                      .filter((kv) => kv.length === 2)
                      .map(([t, p]) => ({ temp_c: t!.trim(), max_pressure_bar: p!.trim() }));
                    setPtCurveRows((prev) => [
                      ...prev,
                      {
                        standard_code: ptStd,
                        rating_class: ptClass.trim(),
                        material_group: ptGroup.trim(),
                        min_hydrotest_divisor: ptDivisor.trim(),
                        knots,
                        bibliographic_citation: primaryCitation.trim(),
                      },
                    ]);
                  }}
                >
                  + Add P-T Curve
                </button>
              </div>
            )}

            {domainTab === "FLUIDS" && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "8px", alignItems: "end" }}>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Fluid Key</span>
                  <input type="text" class="ap-input" value={fdKey} onInput={(e) => setFdKey((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Epistemic Regime</span>
                  <select class="ap-select" value={fdRegime} onChange={(e) => setFdRegime((e.target as HTMLSelectElement).value)}>
                    <option value="F1_PURE_KNOWN">F1 · Pure Known Media</option>
                    <option value="F2_CONCENTRATION_BOX">F2 · Concentration Interval</option>
                    <option value="F3_OPEN_HUMILITY">F3 · Open Mixture (Abstain)</option>
                  </select>
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Min Plausible SG (0.05–15.0)</span>
                  <input type="text" class="ap-input ap-tabular" value={fdMinSg} onInput={(e) => setFdMinSg((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Lexical Aliases (comma-separated)</span>
                  <input type="text" class="ap-input" value={fdAliasesCsv} onInput={(e) => setFdAliasesCsv((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", alignItems: "center", gap: "6px", paddingBottom: "6px" }}>
                  <input
                    type="checkbox"
                    checked={fdAmbientAllowed}
                    onChange={(e) => setFdAmbientAllowed((e.target as HTMLInputElement).checked)}
                  />
                  <span>Ambient Default Allowed</span>
                </label>
                <button
                  type="button"
                  data-testid="add-fluid-row-btn"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  disabled={!canStewardAuthor || !primaryCitation.trim()}
                  onClick={() => {
                    setFluidRows((prev) => [
                      ...prev,
                      {
                        fluid_key: fdKey.trim(),
                        epistemic_regime: fdRegime,
                        aliases: fdAliasesCsv
                          .split(",")
                          .map((a) => a.trim())
                          .filter(Boolean),
                        min_sg: fdMinSg.trim(),
                        allows_ambient_default: fdAmbientAllowed,
                        bibliographic_citation: primaryCitation.trim(),
                      },
                    ]);
                  }}
                >
                  + Add Fluid Profile
                </button>
              </div>
            )}

            {domainTab === "MATERIALS" && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "8px", alignItems: "end" }}>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Material ID</span>
                  <input type="text" class="ap-input" value={mtId} onInput={(e) => setMtId((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Structural Class</span>
                  <select class="ap-select" value={mtClass} onChange={(e) => setMtClass((e.target as HTMLSelectElement).value)}>
                    <option value="EXOTIC_ALLOY">Exotic Alloy</option>
                    <option value="METALLIC_SS">Stainless Steel</option>
                    <option value="METALLIC_CS">Carbon Steel / Non-Ferrous</option>
                    <option value="POLYMER_OR_LINED">Polymer / Fluoropolymer Lining</option>
                  </select>
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Min Temp (°C)</span>
                  <input type="text" class="ap-input ap-tabular" value={mtMinTemp} onInput={(e) => setMtMinTemp((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Max Temp (°C)</span>
                  <input type="text" class="ap-input ap-tabular" value={mtMaxTemp} onInput={(e) => setMtMaxTemp((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Max Pressure (bar)</span>
                  <input type="text" class="ap-input ap-tabular" value={mtMaxPress} onInput={(e) => setMtMaxPress((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Species ID</span>
                  <input type="text" class="ap-input" value={mtSpecies} onInput={(e) => setMtSpecies((e.target as HTMLInputElement).value.toUpperCase())} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Max Conc (%)</span>
                  <input type="text" class="ap-input ap-tabular" value={mtConc} onInput={(e) => setMtConc((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Band Temp (°C)</span>
                  <input type="text" class="ap-input ap-tabular" value={mtBandTemp} onInput={(e) => setMtBandTemp((e.target as HTMLInputElement).value)} />
                </label>
                <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  <span>Isocorrosion Verdict</span>
                  <select class="ap-select" value={mtVerdict} onChange={(e) => setMtVerdict((e.target as HTMLSelectElement).value)}>
                    <option value="COMPATIBLE_PASS">Compatible Pass</option>
                    <option value="GUARDED_AMBER">Guarded Advisory</option>
                    <option value="INCOMPATIBLE_VETO">Incompatible Veto</option>
                  </select>
                </label>
                <button
                  type="button"
                  data-testid="add-material-row-btn"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  disabled={!canStewardAuthor || !primaryCitation.trim()}
                  onClick={() => {
                    setMaterialRows((prev) => [
                      ...prev,
                      {
                        material_id: mtId.trim(),
                        structural_class: mtClass,
                        min_temp_c: mtMinTemp.trim(),
                        max_temp_c: mtMaxTemp.trim(),
                        max_pressure_bar: mtMaxPress.trim(),
                        isocorrosion_bands: [
                          {
                            species_id: mtSpecies.trim(),
                            max_conc_pct: mtConc.trim(),
                            max_temp_c: mtBandTemp.trim(),
                            verdict: mtVerdict,
                          },
                        ],
                        bibliographic_citation: primaryCitation.trim(),
                      },
                    ]);
                  }}
                >
                  + Add Material Band
                </button>
              </div>
            )}

            {/* CSV / TSV Tabular Paste Area */}
            <div
              style={{
                paddingTop: "12px",
                borderTop: "1px solid rgba(0,0,0,0.06)",
                display: "flex",
                flexDirection: "column",
                gap: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                <strong style={{ fontSize: "12.5px", color: "#424245" }}>
                  CSV / TSV Tabular Paste ({domainTab})
                </strong>
                <button
                  type="button"
                  data-testid="parse-standards-csv-btn"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  disabled={!canStewardAuthor || !csvText.trim()}
                  onClick={handleParseCsvRows}
                >
                  Parse Tabular Rows
                </button>
              </div>
              <textarea
                rows={3}
                class="ap-input"
                data-testid="standards-csv-paste-textarea"
                placeholder="Paste comma- or tab-separated rows from an engineering spreadsheet…"
                value={csvText}
                onInput={(e) => setCsvText((e.target as HTMLTextAreaElement).value)}
                style={{ width: "100%", fontFamily: "var(--ap-mono)", fontSize: "11.5px" }}
              />
              {csvParseStatus && (
                <div style={{ fontSize: "11.5px", color: "#15803D" }}>{csvParseStatus}</div>
              )}
            </div>
          </div>
        ) : (
          /* Path 2: Reference PDF `[bbox]` Sheet Importer */
          <div
            class="ap-card"
            data-testid="standards-pdf-bbox-importer"
            style={{ padding: "18px", display: "flex", flexDirection: "column", gap: "12px" }}
          >
            <div>
              <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                Reference Handbook Sheet Importer ([bbox] Provenance Linked)
              </strong>
              <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                Extract structured rows from a cited ASME, EN, or DECHEMA standards table page and pass immediately
                through the Ring-2 Symbolic Standards Prover.
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: "8px" }}>
              <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Page Number</span>
                <input
                  type="number"
                  min={1}
                  class="ap-input ap-tabular"
                  value={refPageNumber}
                  onInput={(e) => setRefPageNumber((e.target as HTMLInputElement).value)}
                />
              </label>
              <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>x0 (bps)</span>
                <input
                  type="number"
                  class="ap-input ap-tabular"
                  value={refX0Bps}
                  onInput={(e) => setRefX0Bps((e.target as HTMLInputElement).value)}
                />
              </label>
              <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>y0 (bps)</span>
                <input
                  type="number"
                  class="ap-input ap-tabular"
                  value={refY0Bps}
                  onInput={(e) => setRefY0Bps((e.target as HTMLInputElement).value)}
                />
              </label>
              <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>x1 (bps)</span>
                <input
                  type="number"
                  class="ap-input ap-tabular"
                  value={refX1Bps}
                  onInput={(e) => setRefX1Bps((e.target as HTMLInputElement).value)}
                />
              </label>
              <label style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>y1 (bps)</span>
                <input
                  type="number"
                  class="ap-input ap-tabular"
                  value={refY1Bps}
                  onInput={(e) => setRefY1Bps((e.target as HTMLInputElement).value)}
                />
              </label>
            </div>

            <textarea
              rows={4}
              class="ap-input"
              data-testid="reference-sheet-markdown-input"
              placeholder="Paste OCR table markdown or handbook rows from the cited PDF page…"
              value={refSheetText}
              onInput={(e) => setRefSheetText((e.target as HTMLTextAreaElement).value)}
              style={{ width: "100%", fontFamily: "var(--ap-mono)", fontSize: "11.5px" }}
            />

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                {sourceAnchorSha256
                  ? `Linked [bbox] Anchor Digest: ${sourceAnchorSha256.slice(0, 16)}…`
                  : "Extracts candidate rows and pins [bbox] coordinates for audit traceability."}
              </span>
              <button
                type="button"
                data-testid="import-reference-sheet-btn"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={busy || !canStewardAuthor || !refSheetText.trim() || !primaryCitation.trim()}
                onClick={() => {
                  void onImportReferenceSheet({
                    vertical_slug: verticalSlug,
                    table_domain: domainTab,
                    extracted_markdown_or_text: refSheetText.trim(),
                    bibliographic_citation: primaryCitation.trim(),
                    page_number: Math.max(1, Math.trunc(Number(refPageNumber) || 1)),
                    bbox_bps: {
                      x0_bps: Math.max(0, Math.trunc(Number(refX0Bps) || 0)),
                      y0_bps: Math.max(0, Math.trunc(Number(refY0Bps) || 0)),
                      x1_bps: Math.min(10000, Math.trunc(Number(refX1Bps) || 10000)),
                      y1_bps: Math.min(10000, Math.trunc(Number(refY1Bps) || 10000)),
                    },
                  }).then((imported) => {
                    if (!imported) {
                      return;
                    }
                    setSourceAnchorSha256(imported.source_anchor_sha256);
                    if (imported.proposed_flanges.length > 0) {
                      setFlangeRows((prev) => [...prev, ...imported.proposed_flanges]);
                    }
                    if (imported.proposed_pt_curves.length > 0) {
                      setPtCurveRows((prev) => [...prev, ...imported.proposed_pt_curves]);
                    }
                    if (imported.proposed_fluids.length > 0) {
                      setFluidRows((prev) => [...prev, ...imported.proposed_fluids]);
                    }
                    if (imported.proposed_materials.length > 0) {
                      setMaterialRows((prev) => [...prev, ...imported.proposed_materials]);
                    }
                  });
                }}
              >
                Import &amp; Link [bbox] Rows
              </button>
            </div>
          </div>
        )}

        {/* Symbolic Prover Receipt & Red Safety Relaxation Guard */}
        <div
          class="ap-card"
          data-testid="symbolic-standards-prover-card"
          style={{
            padding: "16px 18px",
            background: "#F5F5F7",
            display: "flex",
            flexDirection: "column",
            gap: "12px",
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "10px",
            }}
          >
            <div>
              <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                Ring-2 Symbolic Standards Prover ({totalStagedRows} staged row{totalStagedRows === 1 ? "" : "s"})
              </strong>
              <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                Verifies exact Decimal bounds, flange geometry (OD &gt; PCD &gt; Hole Dia), monotone P-T derating, and
                non-weakening safety guards.
              </div>
            </div>

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              {totalStagedRows > 0 && (
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  disabled={busy}
                  onClick={() => {
                    setFlangeRows([]);
                    setPtCurveRows([]);
                    setFluidRows([]);
                    setMaterialRows([]);
                  }}
                >
                  Clear Draft Rows
                </button>
              )}
              <button
                type="button"
                data-testid="prove-and-stage-standards-draft-btn"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={
                  busy ||
                  !canStewardAuthor ||
                  totalStagedRows === 0 ||
                  !primaryCitation.trim() ||
                  !targetSemver.trim()
                }
                onClick={() => {
                  void onProveAndStageDraft({
                    vertical_slug: verticalSlug,
                    base_pack_semver: baseSemver,
                    target_pack_semver: targetSemver.trim(),
                    flange_drillings_delta: flangeRows,
                    pt_curves_delta: ptCurveRows,
                    fluid_profiles_delta: fluidRows,
                    materials_and_corrosion_delta: { materials: materialRows },
                    bibliographic_citation: primaryCitation.trim(),
                    source_anchor_sha256: sourceAnchorSha256,
                    source_bbox_json: sourceAnchorSha256
                      ? {
                          page_number: Math.max(1, Math.trunc(Number(refPageNumber) || 1)),
                          x0_bps: Math.max(0, Math.trunc(Number(refX0Bps) || 0)),
                          y0_bps: Math.max(0, Math.trunc(Number(refY0Bps) || 0)),
                          x1_bps: Math.min(10000, Math.trunc(Number(refX1Bps) || 10000)),
                          y1_bps: Math.min(10000, Math.trunc(Number(refY1Bps) || 10000)),
                        }
                      : null,
                    safety_relaxation_justification: relaxationJustification.trim() || null,
                  });
                }}
              >
                {busy ? "Running Symbolic Prover…" : "Prove & Stage Release Draft"}
              </button>
            </div>
          </div>

          {lastProofReceipt && (
            <div
              data-testid="symbolic-proof-receipt-banner"
              style={{
                padding: "10px 12px",
                borderRadius: "10px",
                background: lastProofReceipt.passed ? "#E8F8EE" : "#FEF2F2",
                border: `1px solid ${lastProofReceipt.passed ? "#BBF7D0" : "#FCA5A5"}`,
                color: lastProofReceipt.passed ? "#15803D" : "#B91C1C",
                fontSize: "12.5px",
                display: "flex",
                flexDirection: "column",
                gap: "4px",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "6px", fontWeight: 600 }}>
                {lastProofReceipt.passed ? <CheckCircleIcon size={14} /> : <AlertIcon size={14} />}
                <span>
                  {lastProofReceipt.passed
                    ? `Symbolic Proof Passed (+${lastProofReceipt.added_flange_count} flanges · +${lastProofReceipt.added_pt_curve_count} P-T curves · +${lastProofReceipt.added_fluid_count} fluids · +${lastProofReceipt.added_material_or_corrosion_count} materials)`
                    : `Symbolic Proof Rejected: ${lastProofReceipt.violation_codes.join(", ")}`}
                </span>
              </div>
              {lastProofReceipt.violation_details.map((v, i) => (
                <div key={i} style={{ fontSize: "12px" }}>
                  • {v}
                </div>
              ))}
            </div>
          )}

          {/* Red Safety Relaxation Warning Input */}
          {anyRelaxationWarning && (
            <div
              data-testid="safety-relaxation-warning-box"
              style={{
                padding: "12px 14px",
                borderRadius: "10px",
                background: "#FEF2F2",
                border: "1px solid #FCA5A5",
                color: "#B91C1C",
                display: "flex",
                flexDirection: "column",
                gap: "8px",
                fontSize: "12.5px",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "6px", fontWeight: 600 }}>
                <AlertIcon size={14} />
                <span>Safety Relaxation Warning — Explicit Safety Approver Justification Required</span>
              </div>
              <div>
                This draft raises an existing pressure/temperature bound or relaxes a corrosion veto. A distinct Safety
                Approver must provide an engineering justification before sealing.
              </div>
              <input
                type="text"
                data-testid="safety-relaxation-justification-input"
                class="ap-input"
                placeholder="Safety Approver engineering justification (min 10 characters)…"
                value={relaxationJustification}
                onInput={(e) => setRelaxationJustification((e.target as HTMLInputElement).value)}
                style={{ background: "#FFFFFF" }}
              />
            </div>
          )}
        </div>

        {/* Inline What-If Sandbox Preview */}
        <div
          class="ap-card"
          style={{
            padding: "14px 18px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <div style={{ fontSize: "12.5px" }}>
            <strong>4-Mode What-If Sandbox Preview</strong>
            <div style={{ color: "#6E6E73", fontSize: "12px" }}>
              {whatIfPreviewResult
                ? `Preview Verdict: ${
                    whatIfPreviewResult.clearance_verdict?.attention ??
                    whatIfPreviewResult.pt_verdict?.status ??
                    whatIfPreviewResult.corrosion_verdict?.overall_verdict ??
                    "Evaluated"
                  }`
                : "Simulate bore/flange clearance & fluid buoyancy before sealing."}
            </div>
          </div>
          <button
            type="button"
            data-testid="authoring-what-if-preview-btn"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            disabled={whatIfPreviewBusy}
            onClick={() => {
              setWhatIfPreviewBusy(true);
              const sampleDn = flangeRows[0]?.nominal_dn ?? 20;
              const sampleRating = flangeRows[0]?.rating_class ?? "CLASS_300";
              const sampleSg = fluidRows[0]?.min_sg ?? "0.50";
              void onEvaluateWhatIfPreview({
                mode: "BORE_AND_FLANGE",
                family_code: "",
                nominal_dn: sampleDn,
                buyer_norm_standard: flangeRows[0]?.standard_code ?? "ASME_B16_5",
                buyer_rating_code: sampleRating,
                instrument_norm_standard: flangeRows[0]?.standard_code ?? "ASME_B16_5",
                instrument_rating_code: sampleRating,
                schedule_code: "SCH_40",
                operating_sg: sampleSg,
              })
                .then(setWhatIfPreviewResult)
                .finally(() => setWhatIfPreviewBusy(false));
            }}
          >
            {whatIfPreviewBusy ? "Simulating…" : "Run What-If Preview"}
          </button>
        </div>

        {/* 2-Touch `SAFETY_APPROVER` Seal Queue */}
        <div class="ap-card" style={{ padding: "18px", display: "flex", flexDirection: "column", gap: "12px" }}>
          <div>
            <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
              Staged Standards Releases Awaiting 2-Touch Seal ({stagedReadyDrafts.length})
            </strong>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              A distinct Safety Approver (&le; 15m step-up) countersigns and seals the release into PostgreSQL + WORM
              Blob.
            </div>
          </div>

          {stagedReadyDrafts.length === 0 ? (
            <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
              No staged standards drafts awaiting peer seal. Stage a proven draft above to enable 2-Touch sealing.
            </div>
          ) : (
            <div class="ap-list">
              {stagedReadyDrafts.map((dr) => {
                const isSelfProposer = Boolean(
                  currentPrincipalOid && dr.proposer_entra_oid === currentPrincipalOid
                );
                const needsRelaxationReason =
                  dr.has_safety_relaxation_warning && relaxationJustification.trim().length < 10;
                return (
                  <div key={dr.draft_id} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                    <div>
                      <div style={{ fontSize: "13.5px", fontWeight: 600, color: "#1D1D1F" }}>
                        {dr.vertical_slug} · {dr.base_pack_semver} → {dr.target_pack_semver}
                      </div>
                      <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                        Proposed by {dr.proposer_display_name} · Citation: {dr.bibliographic_citation}
                      </div>
                    </div>

                    {isSelfProposer ? (
                      <span style={{ fontSize: "12px", color: "#B45309", fontWeight: 600 }}>
                        Awaiting Distinct Safety Approver
                      </span>
                    ) : (
                      <button
                        type="button"
                        data-testid="seal-normative-standards-pack-btn"
                        class="ap-btn ap-btn-green ap-btn-sm"
                        disabled={!canSafetyApprove || busy || needsRelaxationReason}
                        onClick={() => {
                          void onSealStagedDraft({
                            draftId: dr.draft_id,
                            safetyRelaxationJustification: dr.has_safety_relaxation_warning
                              ? relaxationJustification.trim()
                              : null,
                          });
                        }}
                      >
                        Countersign &amp; Seal Standards Pack
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

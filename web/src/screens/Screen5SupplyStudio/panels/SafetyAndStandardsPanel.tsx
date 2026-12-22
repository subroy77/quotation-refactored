/**
 * Props-Pure `Screen 5B-Safety` Physics, Corrosion, Clearance & Statutory Studio Panel
 * (`web/src/screens/Screen5SupplyStudio/panels/SafetyAndStandardsPanel.tsx` — `CA-10.3`).
 *
 * Enforces `F3=A` (`SAFETY_APPROVER` `Ed25519` WORM ratification & divisor pinning while
 * `CATALOG_STEWARD` / `QUOTATION_ENGINEER` remain read-only + What-If simulation).
 * Strictly props-pure (`#33 [CC-21]` Zero-Tab readiness), zero client storage, zero raw HTML (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import { AlertIcon, CheckCircleIcon, LockIcon, RefreshIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type {
  AvailableVerticalPackDescriptorDto,
  CandidatePackDiffSummaryDto,
  HydrotestDivisorQueueItemDto,
  NormativeFlangeDrillingDeltaRowDto,
  NormativeFluidProfileDeltaRowDto,
  NormativeMaterialDeltaRowDto,
  NormativePackDraftDto,
  NormativePtCurveDeltaRowDto,
  NormativeReferenceSheetImportResultDto,
  NormativeSymbolicProofReceiptDto,
  ReconciliationConflictTicketDto,
  SafetyStudioOverviewDto,
  SafetyWhatIfModeCode,
  SafetyWhatIfResponseDto,
  SpatialProvenanceRefDto,
  SupplyGovernanceProposalDto,
  VerticalPackBindingDto,
} from "../../../types/api";
import {
  NormativeStandardsAuthoringDrawer,
  type StandardsDomainTabId,
} from "./NormativeStandardsAuthoringDrawer";

export interface SafetyAndStandardsPanelProps {
  overview: SafetyStudioOverviewDto | null;
  loading: boolean;
  canSafetyApprove: boolean;
  canStewardAuthor?: boolean;
  stage1Only?: boolean;
  statutoryCertCount?: number;
  currentPrincipalOid?: string | null;
  availableVerticalPacks?: readonly AvailableVerticalPackDescriptorDto[];
  verticalPackBindings?: readonly VerticalPackBindingDto[];
  pendingPackProposals?: readonly SupplyGovernanceProposalDto[];
  candidatePackDiff?: CandidatePackDiffSummaryDto | null;
  normativeDrafts?: readonly NormativePackDraftDto[];
  lastNormativeProofReceipt?: NormativeSymbolicProofReceiptDto | null;
  onRefresh: () => void;
  onRatifyPacks: (packCodes?: string[]) => Promise<void>;
  onBindVerticalPackDualKey?: (params: {
    packCode: string;
    packVersion: string;
    rationale: string;
  }) => Promise<void>;
  onCountersignPackProposal?: (params: {
    proposalId: string;
    expectedPremiseStateSha256: string;
  }) => Promise<void>;
  onProveAndStageNormativeDraft?: (params: {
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
  onImportNormativeReferenceSheet?: (params: {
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
  onSealNormativeDraft?: (params: {
    readonly draftId: string;
    readonly safetyRelaxationJustification: string | null;
  }) => Promise<void>;
  onPinDivisor: (params: {
    familyCode: string;
    scopeTupleKey: string;
    testToMawpDivisor: string;
    premiseBboxSha256: string;
    rationale: string;
    overridePMaxBarG?: string | null;
  }) => Promise<void>;
  onResolveConflict: (params: {
    ticketId: string;
    chosenTMaxC?: string | null;
    rationale: string;
  }) => Promise<void>;
  onUpsertCertificate: (params: {
    certNumber: string;
    jurisdictionCode: string;
    issuingNotifiedBody: string;
    validFromDate: string;
    validUntilDate?: string | null;
    lifecycleStatus?: string;
    coveredFamilies: string[];
    scopeSummary?: string;
  }) => Promise<void>;
  onEvaluateWhatIf: (payload: Record<string, unknown>) => Promise<SafetyWhatIfResponseDto>;
  onJumpToProvenance: (prov: SpatialProvenanceRefDto, label: string) => void;
}

function parseProvenanceFromClaim(raw: Record<string, unknown>): SpatialProvenanceRefDto | null {
  const prov = raw.provenance as Record<string, unknown> | null | undefined;
  if (!prov || typeof prov !== "object") {
    return null;
  }
  const bbox = (prov.bbox_bps as Record<string, unknown> | undefined) ?? {};
  return {
    artifact_id: typeof prov.artifact_id === "string" ? prov.artifact_id : null,
    filename: typeof prov.filename === "string" ? prov.filename : "",
    page_number: typeof prov.page_number === "number" ? prov.page_number : 1,
    anchor_id: typeof prov.anchor_id === "string" ? prov.anchor_id : null,
    bbox_bps: {
      x0_bps: typeof bbox.x0_bps === "number" ? bbox.x0_bps : 0,
      y0_bps: typeof bbox.y0_bps === "number" ? bbox.y0_bps : 0,
      x1_bps: typeof bbox.x1_bps === "number" ? bbox.x1_bps : 10000,
      y1_bps: typeof bbox.y1_bps === "number" ? bbox.y1_bps : 10000,
    },
    premise_sha256: typeof prov.premise_sha256 === "string" ? prov.premise_sha256 : "",
  };
}

function formatClaimSummary(val: unknown): string {
  if (val === null || val === undefined) {
    return "—";
  }
  if (typeof val === "string" || typeof val === "number" || typeof val === "boolean") {
    return String(val);
  }
  if (typeof val === "object") {
    const rec = val as Record<string, unknown>;
    const parts: string[] = [];
    if (rec.material) {
      parts.push(`Material: ${String(rec.material)}`);
    }
    if (rec.t_max_c !== undefined) {
      parts.push(`Max Temp: ${String(rec.t_max_c)} °C`);
    } else if (rec.max_temp_c !== undefined) {
      parts.push(`Max Temp: ${String(rec.max_temp_c)} °C`);
    }
    if (rec.conservative_ceiling !== undefined) {
      parts.push(`Floor Clamp: ${String(rec.conservative_ceiling)} °C`);
    }
    if (parts.length > 0) {
      return parts.join(" · ");
    }
    return Object.entries(rec)
      .slice(0, 4)
      .map(([k, v]) => `${k}=${String(v)}`)
      .join(", ");
  }
  return String(val);
}

export function SafetyAndStandardsPanel(props: SafetyAndStandardsPanelProps) {
  const {
    overview,
    loading,
    canSafetyApprove,
    canStewardAuthor = false,
    stage1Only = false,
    statutoryCertCount,
    currentPrincipalOid = null,
    availableVerticalPacks = [],
    verticalPackBindings = [],
    pendingPackProposals = [],
    candidatePackDiff = null,
    normativeDrafts = [],
    lastNormativeProofReceipt = null,
    onRefresh,
    onRatifyPacks,
    onBindVerticalPackDualKey,
    onCountersignPackProposal,
    onProveAndStageNormativeDraft,
    onImportNormativeReferenceSheet,
    onSealNormativeDraft,
    onPinDivisor,
    onResolveConflict,
    onUpsertCertificate,
    onEvaluateWhatIf,
    onJumpToProvenance,
  } = props;

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [authoringDrawerOpen, setAuthoringDrawerOpen] = useState<boolean>(false);
  const resolvedPackChoices: readonly AvailableVerticalPackDescriptorDto[] =
    availableVerticalPacks.length > 0
      ? availableVerticalPacks
      : [
          {
            pack_code: "process_instrumentation",
            pack_version: "1.0.0",
            display_name: "Process Instrumentation (ASME / EN / DECHEMA)",
          },
          {
            pack_code: "industrial_valves_api6d",
            pack_version: "1.0.0",
            display_name: "Industrial Valves (API 6D / ASME B16.34)",
          },
        ];
  const firstBinding = verticalPackBindings[0];
  const firstBindingRef = firstBinding
    ? `${firstBinding.vertical_slug || firstBinding.pack_code}@${firstBinding.pack_semver || firstBinding.pack_version}`
    : null;
  const fallbackPackRef = `${resolvedPackChoices[0]!.pack_code}@${resolvedPackChoices[0]!.pack_version}`;
  const [selectedPackRef, setSelectedPackRef] = useState<string>(
    firstBindingRef ?? fallbackPackRef
  );
  useEffect(() => {
    if (firstBindingRef && (selectedPackRef === fallbackPackRef || selectedPackRef.startsWith("undefined@"))) {
      setSelectedPackRef(firstBindingRef);
    }
  }, [firstBindingRef]);
  const [packBindRationale, setPackBindRationale] = useState<string>("");
  const [divisorDrafts, setDivisorDrafts] = useState<Record<string, string>>({});
  const [conflictOverrideDrafts, setConflictOverrideDrafts] = useState<Record<string, string>>({});

  // Statutory Certificate form state
  const [certNumber, setCertNumber] = useState<string>("");
  const [certJurisdiction, setCertJurisdiction] = useState<string>("ATEX_EU");
  const [certBody, setCertBody] = useState<string>("");
  const [certValidFrom, setCertValidFrom] = useState<string>("2025-01-01");
  const [certValidUntil, setCertValidUntil] = useState<string>("2028-12-31");
  const [certLifecycle, setCertLifecycle] = useState<string>("ACTIVE");
  const [certFamiliesCsv, setCertFamiliesCsv] = useState<string>("");

  // What-If Sandbox state
  const [whatIfMode, setWhatIfMode] = useState<SafetyWhatIfModeCode>("PT_ENVELOPE");
  const [wiFamily, setWiFamily] = useState<string>("");
  const [wiScope, setWiScope] = useState<string>("POLYMER_PP_PVDF_PTFE");
  const [wiRegime, setWiRegime] = useState<string>("*");
  const [wiPressureBar, setWiPressureBar] = useState<string>("6.0");
  const [wiTempC, setWiTempC] = useState<string>("60.0");
  const [wiStandoff, setWiStandoff] = useState<boolean>(false);

  const [wiSpecies, setWiSpecies] = useState<string>("H2SO4");
  const [wiConcPct, setWiConcPct] = useState<string>("98");
  const [wiMaterial, setWiMaterial] = useState<string>("PP");
  const [wiShield, setWiShield] = useState<string>("");
  const [wiLinerMm, setWiLinerMm] = useState<string>("");

  const [wiDn, setWiDn] = useState<string>("50");
  const [wiBuyerStd, setWiBuyerStd] = useState<string>("ASME_B16_5");
  const [wiBuyerRating, setWiBuyerRating] = useState<string>("CLASS_150");
  const [wiInstStd, setWiInstStd] = useState<string>("ASME_B16_5");
  const [wiInstRating, setWiInstRating] = useState<string>("CLASS_150");
  const [wiSchedule, setWiSchedule] = useState<string>("SCH_80");
  const [wiSg, setWiSg] = useState<string>("0.85");

  const [wiStatJur, setWiStatJur] = useState<string>("");
  const [wiStatMedium, setWiStatMedium] = useState<string>("STEAM_PRESSURE_VESSEL");
  const [wiNamedGas, setWiNamedGas] = useState<string>("");
  const [wiTempClass, setWiTempClass] = useState<string>("T6");
  const [wiNeckTempC, setWiNeckTempC] = useState<string>("55.0");

  const [whatIfResult, setWhatIfResult] = useState<SafetyWhatIfResponseDto | null>(null);
  const [whatIfError, setWhatIfError] = useState<string | null>(null);
  const [whatIfBusy, setWhatIfBusy] = useState<boolean>(false);

  async function runRatify(packCodes?: string[]): Promise<void> {
    setBusyAction("ratify");
    try {
      await onRatifyPacks(packCodes);
    } finally {
      setBusyAction(null);
    }
  }

  async function runPinRow(item: HydrotestDivisorQueueItemDto): Promise<void> {
    const key = `${item.family_code}:${item.scope_tuple_key}`;
    const divVal = (divisorDrafts[key] ?? item.pinned_divisor ?? item.recommended_min_divisor).trim();
    setBusyAction(`pin:${key}`);
    try {
      await onPinDivisor({
        familyCode: item.family_code,
        scopeTupleKey: item.scope_tuple_key,
        testToMawpDivisor: divVal,
        premiseBboxSha256: item.premise_bbox_sha256,
        rationale: `Pinned shop hydrotest divisor ${divVal}x on ${item.family_code} (${item.scope_tuple_key}) from ${item.raw_test_pressure_label}.`,
      });
    } finally {
      setBusyAction(null);
    }
  }

  async function runResolveTicket(tk: ReconciliationConflictTicketDto, useOverride: boolean): Promise<void> {
    const ovStr = (conflictOverrideDrafts[tk.ticket_id] ?? "").trim();
    setBusyAction(`conflict:${tk.ticket_id}`);
    try {
      await onResolveConflict({
        ticketId: tk.ticket_id,
        chosenTMaxC: useOverride && ovStr ? ovStr : null,
        rationale: useOverride
          ? `Approved Safety Approver ceiling override (${ovStr} °C) on ${tk.family_code} after [bbox] brochure review.`
          : `Confirmed conservative safety floor on ${tk.family_code} (${tk.field_key}) after [bbox] brochure review.`,
      });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRegisterCert(): Promise<void> {
    setBusyAction("cert");
    try {
      const fams = certFamiliesCsv
        .split(",")
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean);
      await onUpsertCertificate({
        certNumber: certNumber.trim(),
        jurisdictionCode: certJurisdiction.trim(),
        issuingNotifiedBody: certBody.trim(),
        validFromDate: certValidFrom.trim(),
        validUntilDate: certValidUntil.trim() || null,
        lifecycleStatus: certLifecycle,
        coveredFamilies: fams,
        scopeSummary: `${certJurisdiction} statutory coverage for ${fams.join(", ") || "tenant catalog"}`,
      });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRunWhatIf(customPayload?: Record<string, unknown>): Promise<void> {
    setWhatIfBusy(true);
    setWhatIfError(null);
    try {
      let payload: Record<string, unknown>;
      if (customPayload) {
        payload = customPayload;
      } else if (whatIfMode === "PT_ENVELOPE") {
        payload = {
          mode: "PT_ENVELOPE",
          family_code: wiFamily,
          scope_tuple_key: wiScope,
          service_regime: wiRegime,
          operating_pressure_bar_g: wiPressureBar,
          operating_temp_c: wiTempC,
          has_neck_standoff_extension: wiStandoff,
        };
      } else if (whatIfMode === "CORROSION") {
        payload = {
          mode: "CORROSION",
          family_code: wiFamily,
          species_id: wiSpecies,
          concentration_pct: wiConcPct,
          operating_temp_c: wiTempC,
          primary_material_code: wiMaterial,
          window_shield_code: wiShield || null,
          liner_thickness_mm: wiLinerMm || null,
        };
      } else if (whatIfMode === "BORE_AND_FLANGE") {
        payload = {
          mode: "BORE_AND_FLANGE",
          family_code: wiFamily,
          nominal_dn: Number(wiDn) || 50,
          buyer_norm_standard: wiBuyerStd,
          buyer_rating_code: wiBuyerRating,
          instrument_norm_standard: wiInstStd,
          instrument_rating_code: wiInstRating,
          schedule_code: wiSchedule || null,
          operating_sg: wiSg,
        };
      } else {
        payload = {
          mode: "STATUTORY_COMPLIANCE",
          family_code: wiFamily,
          requires_statutory_approval: true,
          jurisdiction_code: wiStatJur,
          atmosphere_medium: wiStatMedium,
          named_gas_code: wiNamedGas || null,
          required_temp_class: wiTempClass || null,
          process_neck_temp_c: wiNeckTempC,
        };
      }
      const res = await onEvaluateWhatIf(payload);
      setWhatIfResult(res);
    } catch (err) {
      setWhatIfError(err instanceof Error ? err.message : String(err));
      setWhatIfResult(null);
    } finally {
      setWhatIfBusy(false);
    }
  }

  const packs = overview?.normative_packs ?? [];
  const divQueue = overview?.divisor_queue ?? [];
  const safetyConflicts = overview?.physics_and_statutory_conflicts ?? [];
  const certBanner = overview?.certificate_expiry_banner ?? null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="safety-and-standards-panel">
      {/* Top Authority & Verification Summary Strip */}
      <section class="ap-card" style={{ padding: "16px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <span
              data-testid="safety-role-gate-badge"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "5px",
                padding: "4px 10px",
                borderRadius: "999px",
                fontSize: "11.5px",
                fontWeight: 600,
                background: canSafetyApprove ? "#E8F8EE" : "#FEF3C7",
                color: canSafetyApprove ? "#15803D" : "#B45309",
              }}
            >
              {canSafetyApprove ? <CheckCircleIcon size={13} /> : <LockIcon size={12} />}
              <span>
                {canSafetyApprove
                  ? "SAFETY_APPROVER Signing Active (Ed25519 WORM)"
                  : "Read-Only Inspector (Switch Persona Lens to SAFETY_APPROVER to Sign)"}
              </span>
            </span>

            <span style={{ fontSize: "11.5px", color: "#424245", padding: "3px 9px", borderRadius: "999px", background: "#F5F5F7" }}>
              Leaf C2 Lowered: <strong>{overview?.lowered_leaf_c2_family_count ?? 0}</strong> families
            </span>
            <span style={{ fontSize: "11.5px", color: "#15803D", padding: "3px 9px", borderRadius: "999px", background: "#E8F8EE" }}>
              DT-04 Bore Gate: <strong>{overview?.dt04_verified_states ?? 48}/48</strong> states
            </span>
            <span style={{ fontSize: "11.5px", color: "#15803D", padding: "3px 9px", borderRadius: "999px", background: "#E8F8EE" }}>
              DT-05 Statutory Gate: <strong>{overview?.dt05_verified_states ?? 16}/16</strong> states
            </span>
          </div>

          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onRefresh} disabled={loading}>
            <RefreshIcon size={13} />
            <span>{loading ? "Refreshing…" : "Refresh Safety Studio"}</span>
          </button>
        </div>
      </section>

      {/* 1. Stratum-beta Normative Standards Ratifier */}
      <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="normative-packs-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "12px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
              1. Industry Normative Standards Packs (Stratum-β · Authority Tier T3)
              <GlossarySup term="STRATUM_BETA_NORMATIVE_PACK" />
            </h2>
            <span
              style={{
                display: "inline-block",
                marginTop: "4px",
                fontSize: "10.5px",
                fontWeight: 600,
                padding: "2px 8px",
                borderRadius: "999px",
                background: "#FEF3C7",
                color: "#B45309",
              }}
            >
              2-Touch Peer / Solo Safety Approver
            </span>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Ratify SHA-256-locked ASME / EN / DECHEMA / NACE / IEC 60079 statutory datasets so brochure gaps resolve without guessing.
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            {(canStewardAuthor || canSafetyApprove) && onProveAndStageNormativeDraft && (
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                data-testid="open-normative-authoring-drawer-btn"
                disabled={busyAction !== null}
                onClick={() => setAuthoringDrawerOpen(true)}
              >
                <span>+ Author Standards Update (v1.x)</span>
              </button>
            )}

            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              data-testid="ratify-all-packs-btn"
              disabled={!canSafetyApprove || busyAction !== null}
              onClick={() => void runRatify()}
            >
              <CheckCircleIcon size={13} />
              <span>
                {busyAction === "ratify"
                  ? "Signing Ed25519 Pin…"
                  : overview?.all_packs_ratified
                    ? "Re-Verify & Sign All 4 Packs"
                    : "Ratify All 4 Standards Packs (Ed25519)"}
              </span>
            </button>
          </div>
        </div>

        {/* Canonical Stratum-beta Domain Pack Selector, 2-Touch Binding & Candidate Diff (`FR-03 CLAIM-07` & `FR-07`) */}
        <div
          data-testid="canonical-stratum-beta-pack-selector-card"
          style={{
            marginTop: "14px",
            padding: "14px 16px",
            borderRadius: "12px",
            background: "#F5F5F7",
            display: "flex",
            flexDirection: "column",
            gap: "12px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <div style={{ fontSize: "12.5px", color: "#1D1D1F" }}>
              <strong>Active Domain Standards Binding:</strong>{" "}
              {verticalPackBindings.length > 0
                ? verticalPackBindings
                    .map(
                      (b) =>
                        `${b.vertical_slug || b.pack_code} @ ${b.pack_semver || b.pack_version}`
                    )
                    .join(" · ")
                : "Not bound yet — select an installed pack below"}
            </div>
            {normativeDrafts.length > 0 && (
              <span
                style={{
                  padding: "2px 9px",
                  borderRadius: "999px",
                  fontSize: "11px",
                  fontWeight: 600,
                  background: "#EBF5FF",
                  color: "#0071E3",
                }}
              >
                {normativeDrafts.length} Staged Standards Draft(s)
              </span>
            )}
          </div>

          {onBindVerticalPackDualKey && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "8px", alignItems: "end" }}>
              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11.5px", color: "#424245" }}>
                <span>Installed Stratum-β Domain Pack</span>
                <select
                  aria-label="Installed Stratum-beta domain pack"
                  data-testid="stratum-beta-pack-select"
                  class="ap-select"
                  value={selectedPackRef}
                  onChange={(e) => setSelectedPackRef((e.target as HTMLSelectElement).value)}
                  style={{ background: "#FFFFFF" }}
                >
                  {resolvedPackChoices.map((pk) => {
                    const ref = `${pk.pack_code}@${pk.pack_version}`;
                    return (
                      <option key={ref} value={ref}>
                        {pk.display_name || pk.pack_code} ({pk.pack_code} @ {pk.pack_version})
                      </option>
                    );
                  })}
                </select>
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11.5px", color: "#424245" }}>
                <span>2-Touch Binding Note</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Sign-off note for peer review"
                  value={packBindRationale}
                  onInput={(e) => setPackBindRationale((e.target as HTMLInputElement).value)}
                  style={{ background: "#FFFFFF" }}
                />
              </label>

              <button
                type="button"
                data-testid="propose-stratum-beta-pack-bind-btn"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={(!canStewardAuthor && !canSafetyApprove) || busyAction !== null}
                onClick={() => {
                  const [pCode = "", pVer = ""] = selectedPackRef.split("@");
                  if (!pCode || !pVer) {
                    return;
                  }
                  setBusyAction("bind-pack");
                  void onBindVerticalPackDualKey({
                    packCode: pCode,
                    packVersion: pVer,
                    rationale:
                      packBindRationale.trim() ||
                      `Propose 2-Touch binding of ${pCode}@${pVer} in Safety & Standards Studio.`,
                  }).finally(() => setBusyAction(null));
                }}
              >
                {busyAction === "bind-pack" ? "Proposing…" : "Propose Pack Binding (2-Touch)"}
              </button>
            </div>
          )}

          {candidatePackDiff && (
            <div
              data-testid="safety-candidate-pack-diff-banner"
              style={{
                padding: "10px 12px",
                borderRadius: "10px",
                background: "#FFFFFF",
                border: "1px solid rgba(0, 113, 227, 0.22)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "8px",
                fontSize: "12px",
              }}
            >
              <div>
                <strong>Candidate Standards Release Diff:</strong> {candidatePackDiff.vertical_slug}{" "}
                {candidatePackDiff.base_pack_semver ?? candidatePackDiff.current_pack_semver ?? "1.0.0"} →{" "}
                <strong>
                  {candidatePackDiff.target_pack_semver ?? candidatePackDiff.candidate_pack_semver ?? "1.1.0"}
                </strong>{" "}
                (+{candidatePackDiff.added_flange_count ?? 0} flanges · +
                {candidatePackDiff.added_pt_curve_count ?? 0} P-T curves · +
                {candidatePackDiff.added_fluid_count ?? 0} fluids · +{candidatePackDiff.added_synonym_count} synonyms)
              </div>
              {onProveAndStageNormativeDraft && (
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  onClick={() => setAuthoringDrawerOpen(true)}
                >
                  Review &amp; Seal in Studio
                </button>
              )}
            </div>
          )}

          {pendingPackProposals.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              <strong style={{ fontSize: "11.5px", color: "#424245" }}>
                Pending 2-Touch Pack Proposals ({pendingPackProposals.length})
              </strong>
              {pendingPackProposals.map((prop) => {
                const isSelf = Boolean(currentPrincipalOid && prop.proposer_oid === currentPrincipalOid);
                return (
                  <div
                    key={prop.proposal_id}
                    style={{
                      padding: "8px 11px",
                      borderRadius: "8px",
                      background: "#FFFFFF",
                      border: "1px solid rgba(0,0,0,0.07)",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: "8px",
                      fontSize: "12px",
                    }}
                  >
                    <span>
                      <strong>{prop.target_ref}</strong> · Proposed by {prop.proposer_display_name}
                    </span>
                    {isSelf ? (
                      <span style={{ fontSize: "11.5px", color: "#B45309", fontWeight: 600 }}>
                        Awaiting Distinct Peer Signer
                      </span>
                    ) : (
                      onCountersignPackProposal && (
                        <button
                          type="button"
                          class="ap-btn ap-btn-primary ap-btn-sm"
                          disabled={!canSafetyApprove || busyAction !== null}
                          onClick={() => {
                            setBusyAction("countersign-pack");
                            void onCountersignPackProposal({
                              proposalId: prop.proposal_id,
                              expectedPremiseStateSha256: prop.premise_state_sha256,
                            }).finally(() => setBusyAction(null));
                          }}
                        >
                          Countersign Pack Binding
                        </button>
                      )
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div
          style={{
            marginTop: "14px",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(270px, 1fr))",
            gap: "10px",
          }}
        >
          {packs.map((pk) => (
            <div
              key={pk.pack_code}
              style={{
                padding: "12px 14px",
                borderRadius: "10px",
                border: `1px solid ${pk.ratified ? "#BBF7D0" : "rgba(0,0,0,0.08)"}`,
                background: pk.ratified ? "#F8FDF9" : "#FBFBFD",
                display: "flex",
                flexDirection: "column",
                gap: "6px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                <strong style={{ fontSize: "12.5px", color: "#1D1D1F" }}>{pk.title}</strong>
                <span
                  style={{
                    fontSize: "10.5px",
                    fontWeight: 600,
                    padding: "2px 7px",
                    borderRadius: "999px",
                    background: pk.ratified ? "#E8F8EE" : "#FEF3C7",
                    color: pk.ratified ? "#15803D" : "#B45309",
                    whiteSpace: "nowrap",
                  }}
                >
                  {pk.ratified ? "RATIFIED (T3)" : "UNRATIFIED"}
                </span>
              </div>
              <div style={{ fontSize: "11.5px", color: "#6E6E73", lineHeight: 1.4 }}>{pk.bibliographic_citation}</div>
              <div style={{ fontSize: "11px", color: "#86868B", fontFamily: "var(--ap-mono)" }}>
                {pk.item_count} entries · sha256:{pk.dataset_sha256.slice(0, 12)}…
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2. Shop Hydrotest-to-MAWP Safety Divisor Queue (Q-SS-05) */}
      {!stage1Only && (
      <>
      <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="hydrotest-divisor-queue">
        <div>
          <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
            2. Shop Test-Pressure Divisor Queue (HYDROSTATIC_TEST_ONLY · Wall 3 Gate)
            <GlossarySup term="HYDROTEST_MAWP_DIVISOR" />
          </h2>
          <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
            Brochures printing only ambient shop test pressure abstain from operating pressure claims until a Safety Approver pins a divisor (&gt;= 1.500x).
          </p>
        </div>

        {divQueue.length === 0 ? (
          <div style={{ marginTop: "12px", fontSize: "12.5px", color: "#6E6E73" }}>
            No shop test-pressure-only rows detected in current workspace.
          </div>
        ) : (
          <div style={{ marginTop: "12px", display: "flex", flexDirection: "column", gap: "8px" }}>
            {divQueue.map((item) => {
              const rowKey = `${item.family_code}:${item.scope_tuple_key}`;
              const draftVal = divisorDrafts[rowKey] ?? item.pinned_divisor ?? item.recommended_min_divisor;
              const isPinned = item.effective_mawp_bar_g !== null;
              return (
                <div
                  key={rowKey}
                  style={{
                    padding: "11px 14px",
                    borderRadius: "10px",
                    border: `1px solid ${isPinned ? "#BBF7D0" : "#FDE68A"}`,
                    background: isPinned ? "#F8FDF9" : "#FFFDF5",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "10px",
                  }}
                >
                  <div style={{ display: "flex", flexDirection: "column", gap: "3px", minWidth: "260px", flex: "1 1 320px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>
                        {item.family_code} · {item.scope_tuple_key}
                      </strong>
                      <span
                        style={{
                          fontSize: "10.5px",
                          fontWeight: 600,
                          padding: "2px 7px",
                          borderRadius: "999px",
                          background: isPinned ? "#E8F8EE" : "#FEF2F2",
                          color: isPinned ? "#15803D" : "#B91C1C",
                        }}
                      >
                        {isPinned
                          ? `MAWP Pinned: ${item.effective_mawp_bar_g} bar_g (÷${item.pinned_divisor})`
                          : "UNPINNED — Abstains on Pressure"}
                      </span>
                    </div>
                    <div style={{ fontSize: "12px", color: "#424245" }}>
                      Printed Test: <strong>{item.raw_test_pressure_label}</strong> ({item.raw_test_pressure_bar_g} bar_g) · Max Temp:{" "}
                      <strong>{item.t_max_c} °C</strong> · {item.scope_label}
                    </div>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    {item.provenance && (
                      <button
                        type="button"
                        class="ap-btn ap-btn-ghost ap-btn-sm"
                        data-testid="divisor-bbox-jump-btn"
                        onClick={() =>
                          item.provenance &&
                          onJumpToProvenance(
                            item.provenance,
                            `${item.family_code} ${item.raw_test_pressure_label} Test Pressure`
                          )
                        }
                      >
                        [bbox] p.{item.provenance.page_number}
                      </button>
                    )}
                    <label style={{ fontSize: "11.5px", color: "#424245", display: "inline-flex", alignItems: "center", gap: "5px" }}>
                      <span>Divisor:</span>
                      <input
                        type="text"
                        class="ap-input ap-tabular"
                        value={draftVal}
                        disabled={!canSafetyApprove}
                        onInput={(e) =>
                          setDivisorDrafts((prev) => ({
                            ...prev,
                            [rowKey]: (e.target as HTMLInputElement).value,
                          }))
                        }
                        style={{ width: "68px", padding: "4px 7px", fontSize: "12px" }}
                      />
                    </label>
                    <button
                      type="button"
                      class="ap-btn ap-btn-primary ap-btn-sm"
                      data-testid="pin-divisor-btn"
                      disabled={!canSafetyApprove || busyAction !== null}
                      onClick={() => void runPinRow(item)}
                    >
                      {busyAction === `pin:${rowKey}` ? "Signing…" : "Pin Divisor"}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 3. Physics & Statutory Brochure Conflict Resolver (Q-SS-02 / Q-SS-05 / Q-SS-22) */}
      <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="safety-conflict-resolver-card">
        <div>
          <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
            3. Physics &amp; Statutory Brochure Conflict Tickets
            <GlossarySup term="SEMILATTICE_REDUCER" />
          </h2>
          <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
            Intra-PDF or sibling-brochure temperature/pressure contradictions stay clamped to the conservative floor until signed off with [bbox] evidence.
          </p>
        </div>

        {safetyConflicts.length === 0 ? (
          <div style={{ marginTop: "12px", fontSize: "12.5px", color: "#15803D" }}>
            Zero open physics or statutory brochure conflicts.
          </div>
        ) : (
          <div style={{ marginTop: "12px", display: "flex", flexDirection: "column", gap: "10px" }}>
            {safetyConflicts.map((tk) => {
              const isOpen = tk.status === "OPEN";
              return (
                <div
                  key={tk.ticket_id}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "10px",
                    border: `1px solid ${isOpen ? "#FCA5A5" : "#BBF7D0"}`,
                    background: isOpen ? "#FEF2F2" : "#F8FDF9",
                    display: "flex",
                    flexDirection: "column",
                    gap: "8px",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                    <div>
                      <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>
                        {tk.family_code} · {tk.field_key}
                      </strong>{" "}
                      <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>({tk.conflict_code})</span>
                    </div>
                    <span
                      style={{
                        fontSize: "10.5px",
                        fontWeight: 600,
                        padding: "2px 8px",
                        borderRadius: "999px",
                        background: isOpen ? "#FEE2E2" : "#E8F8EE",
                        color: isOpen ? "#B91C1C" : "#15803D",
                      }}
                    >
                      {tk.status}
                    </span>
                  </div>

                  <div style={{ fontSize: "12px", color: "#424245" }}>
                    Active Conservative Floor: <strong>{formatClaimSummary(tk.conservative_floor_value)}</strong>
                  </div>

                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                    {tk.competing_claims.map((cl, idx) => {
                      const prov = parseProvenanceFromClaim(cl);
                      return (
                        <div
                          key={idx}
                          style={{
                            padding: "6px 10px",
                            borderRadius: "8px",
                            background: "#FFFFFF",
                            border: "1px solid rgba(0,0,0,0.08)",
                            fontSize: "11.5px",
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "8px",
                          }}
                        >
                          <span>
                            Claim #{idx + 1}: <strong>{formatClaimSummary(cl.claim_value)}</strong>
                          </span>
                          {prov && (
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              onClick={() =>
                                onJumpToProvenance(
                                  prov,
                                  `${tk.family_code} Claim #${idx + 1} (${formatClaimSummary(cl.claim_value)})`
                                )
                              }
                            >
                              [bbox] {prov.filename || tk.family_code} p.{prov.page_number}
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", marginTop: "2px" }}>
                    <button
                      type="button"
                      class="ap-btn ap-btn-primary ap-btn-sm"
                      data-testid="confirm-floor-conflict-btn"
                      disabled={!canSafetyApprove || busyAction !== null}
                      onClick={() => void runResolveTicket(tk, false)}
                    >
                      Confirm Conservative Floor (Ed25519)
                    </button>
                    <input
                      type="text"
                      class="ap-input ap-tabular"
                      placeholder="Override °C (e.g. 80)"
                      disabled={!canSafetyApprove}
                      value={conflictOverrideDrafts[tk.ticket_id] ?? ""}
                      onInput={(e) =>
                        setConflictOverrideDrafts((prev) => ({
                          ...prev,
                          [tk.ticket_id]: (e.target as HTMLInputElement).value,
                        }))
                      }
                      style={{ width: "136px", padding: "4px 8px", fontSize: "12px", background: "#FFFFFF" }}
                    />
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={
                        !canSafetyApprove ||
                        busyAction !== null ||
                        !(conflictOverrideDrafts[tk.ticket_id] ?? "").trim()
                      }
                      onClick={() => void runResolveTicket(tk, true)}
                    >
                      Sign Override
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
      </>
      )}

      {/* 4. Statutory Certificate Register & 60/30/0-Day Expiry Gate (Q-SS-09) */}
      <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="statutory-cert-register">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
              {stage1Only ? "2." : "4."} Statutory Certificate Register &amp; 60/30/0-Day Expiry Gate (Tier T1)
              <GlossarySup term="CERT_EXPIRY_ZERO_CRON_BANNER" />
            </h2>
            <span style={{ fontSize: "10.5px", fontWeight: 600, padding: "2px 8px", borderRadius: "999px", background: "#FEF3C7", color: "#B45309" }}>
              Solo Safety Approver
            </span>
          </div>
          <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
            Brochure Ex / ATEX / IECEx / statutory pressure-code text alone stays Tier T2 (AMBER hold); bind a verified Tier T1 certificate to unlock GREEN statutory pass.
          </p>
          {(statutoryCertCount ?? certBanner?.items.length ?? 0) === 0 && (
            <div
              data-testid="zero-statutory-certs-warning"
              style={{
                marginTop: "8px",
                padding: "7px 12px",
                borderRadius: "8px",
                background: "#FFFDF5",
                border: "1px solid #FDE68A",
                color: "#92400E",
                fontSize: "12px",
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                fontWeight: 600,
              }}
            >
              <AlertIcon size={13} />
              <span>0 Statutory Certs registered — hazardous-area ATEX/PESO/IBR enquiries will ABSTAIN until added.</span>
            </div>
          )}
        </div>

        <div
          style={{
            marginTop: "12px",
            padding: "12px 14px",
            borderRadius: "10px",
            background: "#F5F5F7",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(165px, 1fr))",
            gap: "8px",
            alignItems: "end",
          }}
        >
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Certificate Number</span>
            <input
              type="text"
              class="ap-input"
              placeholder="e.g. CERT-2026-001"
              value={certNumber}
              disabled={!canSafetyApprove}
              onInput={(e) => setCertNumber((e.target as HTMLInputElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Jurisdiction</span>
            <select
              class="ap-input"
              value={certJurisdiction}
              disabled={!canSafetyApprove}
              onChange={(e) => setCertJurisdiction((e.target as HTMLSelectElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            >
              <option value="ATEX_EU">ATEX_EU (2014/34/EU)</option>
              <option value="IECEX">IECEX (International)</option>
              <option value="PESO_CCOE">PESO_CCOE (Hazardous Ex)</option>
              <option value="IBR_INDIA">IBR_INDIA (Pressure Vessel / Steam)</option>
              <option value="UKCA">UKCA</option>
              <option value="CRN_CANADA">CRN_CANADA</option>
            </select>
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Notified Body</span>
            <input
              type="text"
              class="ap-input"
              placeholder="Issuing Notified Body"
              value={certBody}
              disabled={!canSafetyApprove}
              onInput={(e) => setCertBody((e.target as HTMLInputElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Valid From (YYYY-MM-DD)</span>
            <input
              type="text"
              class="ap-input ap-tabular"
              value={certValidFrom}
              disabled={!canSafetyApprove}
              onInput={(e) => setCertValidFrom((e.target as HTMLInputElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Valid Until (YYYY-MM-DD)</span>
            <input
              type="text"
              class="ap-input ap-tabular"
              value={certValidUntil}
              disabled={!canSafetyApprove}
              onInput={(e) => setCertValidUntil((e.target as HTMLInputElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Lifecycle</span>
            <select
              class="ap-input"
              value={certLifecycle}
              disabled={!canSafetyApprove}
              onChange={(e) => setCertLifecycle((e.target as HTMLSelectElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            >
              <option value="ACTIVE">ACTIVE</option>
              <option value="SUSPENDED">SUSPENDED</option>
              <option value="EMERGENCY_REVOKED">EMERGENCY_REVOKED</option>
            </select>
          </label>
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Covered Families (CSV)</span>
            <input
              type="text"
              class="ap-input"
              value={certFamiliesCsv}
              disabled={!canSafetyApprove}
              onInput={(e) => setCertFamiliesCsv((e.target as HTMLInputElement).value)}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>
          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            data-testid="register-cert-btn"
            disabled={!canSafetyApprove || busyAction !== null}
            onClick={() => void handleRegisterCert()}
          >
            {busyAction === "cert" ? "Signing…" : "Register T1 Cert (Ed25519)"}
          </button>
        </div>

        {certBanner && certBanner.items.length > 0 && (
          <div style={{ marginTop: "12px", display: "flex", flexDirection: "column", gap: "6px" }}>
            {certBanner.items.map((ci) => {
              const isRed = ci.alert_band === "RED_EXPIRED_OR_REVOKED";
              const isAmber =
                ci.alert_band === "URGENT_30D_AMBER" || ci.alert_band === "WARNING_60D_AMBER";
              return (
                <div
                  key={ci.cert_id}
                  style={{
                    padding: "9px 12px",
                    borderRadius: "8px",
                    border: `1px solid ${isRed ? "#FCA5A5" : isAmber ? "#FDE68A" : "#BBF7D0"}`,
                    background: isRed ? "#FEF2F2" : isAmber ? "#FFFDF5" : "#F8FDF9",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "8px",
                    fontSize: "12px",
                  }}
                >
                  <div>
                    <strong>{ci.cert_number}</strong> · {ci.jurisdiction_code} ({ci.issuing_notified_body}) · Families:{" "}
                    <code>{ci.covered_families.join(", ") || "*"}</code>
                  </div>
                  <span
                    style={{
                      fontSize: "11px",
                      fontWeight: 600,
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: isRed ? "#FEE2E2" : isAmber ? "#FEF3C7" : "#E8F8EE",
                      color: isRed ? "#B91C1C" : isAmber ? "#B45309" : "#15803D",
                    }}
                  >
                    {ci.alert_band}
                    {ci.days_remaining !== null ? ` (${ci.days_remaining}d · exp ${ci.valid_until_date})` : ""}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 5. Interactive < 2 ms Safety What-If Sandbox */}
      {!stage1Only && (
      <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="safety-what-if-sandbox">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
              5. Interactive Safety What-If Sandbox (&lt; 2 ms Pure Decimal)
              <GlossarySup term="THREE_ZONE_THERMAL_MEET" />
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Test real operating demands against lowered P-T 3-zone envelopes, 2D corrosion vectors, pipe-bore clearance (DT-04), and statutory / IBR rules (DT-05).
            </p>
          </div>

          <div class="ap-seg">
            {(
              [
                { id: "ALL" as SafetyWhatIfModeCode, label: "All Envelopes" },
                { id: "PT_ENVELOPE" as SafetyWhatIfModeCode, label: "P-T & 3-Zone" },
                { id: "CORROSION" as SafetyWhatIfModeCode, label: "2D Corrosion" },
                { id: "BORE_AND_FLANGE" as SafetyWhatIfModeCode, label: "Bore & Flange (DT-04)" },
                { id: "STATUTORY_COMPLIANCE" as SafetyWhatIfModeCode, label: "Statutory Compliance (DT-05)" },
              ] as const
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                class={`ap-seg-btn${whatIfMode === m.id ? " active" : ""}`}
                onClick={() => {
                  setWhatIfMode(m.id);
                  setWhatIfResult(null);
                }}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        {/* 1-Click Real Scenarios */}
        <div style={{ marginTop: "10px", display: "flex", gap: "6px", flexWrap: "wrap" }}>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const fam = wiFamily.trim() || overview?.divisor_queue?.[0]?.family_code || "";
              setWhatIfMode("PT_ENVELOPE");
              setWiFamily(fam);
              setWiScope("POLYMER_PP_PVDF_PTFE");
              setWiRegime("*");
              setWiPressureBar("6.0");
              setWiTempC("60.0");
              setWiStandoff(false);
              void handleRunWhatIf({
                mode: "PT_ENVELOPE",
                family_code: fam,
                scope_tuple_key: "POLYMER_PP_PVDF_PTFE",
                service_regime: "*",
                operating_pressure_bar_g: "6.0",
                operating_temp_c: "60.0",
              });
            }}
          >
            Preset: Polymer @ 6 bar vs Hydrotest Envelope
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const fam = wiFamily.trim() || overview?.divisor_queue?.[0]?.family_code || "";
              setWhatIfMode("PT_ENVELOPE");
              setWiFamily(fam);
              setWiScope("FLUOROPOLYMER_COATED");
              setWiRegime("*");
              setWiPressureBar("3.0");
              setWiTempC("135.0");
              setWiStandoff(true);
              void handleRunWhatIf({
                mode: "PT_ENVELOPE",
                family_code: fam,
                scope_tuple_key: "FLUOROPOLYMER_COATED",
                service_regime: "*",
                operating_pressure_bar_g: "3.0",
                operating_temp_c: "135.0",
                has_neck_standoff_extension: true,
              });
            }}
          >
            Preset: 135°C Standoff vs 120°C Lined Z1
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const fam = wiFamily.trim() || overview?.divisor_queue?.[0]?.family_code || "";
              setWhatIfMode("CORROSION");
              setWiFamily(fam);
              setWiSpecies("HF");
              setWiConcPct("5");
              setWiTempC("30");
              setWiMaterial("CS");
              setWiShield("OPTICAL_WINDOW_SHIELD");
              void handleRunWhatIf({
                mode: "CORROSION",
                family_code: fam,
                species_id: "HF",
                concentration_pct: "5",
                operating_temp_c: "30",
                primary_material_code: "CS",
                window_shield_code: "OPTICAL_WINDOW_SHIELD",
              });
            }}
          >
            Preset: 5% HF on Optical Window vs PCTFE
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const fam = wiFamily.trim() || overview?.divisor_queue?.[0]?.family_code || "";
              setWhatIfMode("BORE_AND_FLANGE");
              setWiFamily(fam);
              setWiDn("50");
              setWiBuyerStd("ASME_B16_5");
              setWiBuyerRating("CLASS_150");
              setWiInstStd("ASME_B16_5");
              setWiInstRating("CLASS_150");
              setWiSchedule("SCH_80");
              setWiSg("0.85");
              void handleRunWhatIf({
                mode: "BORE_AND_FLANGE",
                family_code: fam,
                nominal_dn: 50,
                buyer_norm_standard: "ASME_B16_5",
                buyer_rating_code: "CLASS_150",
                instrument_norm_standard: "ASME_B16_5",
                instrument_rating_code: "CLASS_150",
                schedule_code: "SCH_80",
                operating_sg: "0.85",
              });
            }}
          >
            Preset: 50 NB ASME 150# Sch 80 Bore Clearance
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const fam = wiFamily.trim() || overview?.divisor_queue?.[0]?.family_code || "";
              const jur = wiStatJur.trim() || "ATEX_EU";
              setWhatIfMode("STATUTORY_COMPLIANCE");
              setWiFamily(fam);
              setWiStatJur(jur);
              setWiStatMedium("STEAM_PRESSURE_VESSEL");
              void handleRunWhatIf({
                mode: "STATUTORY_COMPLIANCE",
                family_code: fam,
                requires_statutory_approval: true,
                jurisdiction_code: jur,
                atmosphere_medium: "STEAM_PRESSURE_VESSEL",
              });
            }}
          >
            Preset: Statutory Pressure Duty → Series Cousin
          </button>
        </div>

        {/* Mode-specific controls */}
        <div
          style={{
            marginTop: "12px",
            padding: "12px 14px",
            borderRadius: "10px",
            background: "#F5F5F7",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(145px, 1fr))",
            gap: "8px",
            alignItems: "end",
          }}
        >
          <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
            <span>Family Code</span>
            <input
              type="text"
              class="ap-input"
              placeholder="Family code"
              value={wiFamily}
              onInput={(e) => setWiFamily((e.target as HTMLInputElement).value.toUpperCase())}
              style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
            />
          </label>

          {whatIfMode === "PT_ENVELOPE" && (
            <>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Scope Key</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiScope}
                  onInput={(e) => setWiScope((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Regime (* / STEAM / NON_STEAM)</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiRegime}
                  onInput={(e) => setWiRegime((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Demand Pressure (bar_g)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiPressureBar}
                  onInput={(e) => setWiPressureBar((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Demand Temp (°C)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiTempC}
                  onInput={(e) => setWiTempC((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "inline-flex", alignItems: "center", gap: "6px", paddingBottom: "6px" }}>
                <input
                  type="checkbox"
                  checked={wiStandoff}
                  onChange={(e) => setWiStandoff((e.target as HTMLInputElement).checked)}
                />
                <span>Z2 Neck Standoff</span>
              </label>
            </>
          )}

          {whatIfMode === "CORROSION" && (
            <>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Chemical Species</span>
                <select
                  class="ap-input"
                  value={wiSpecies}
                  onChange={(e) => setWiSpecies((e.target as HTMLSelectElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                >
                  {(overview?.available_species ?? []).map((sp) => (
                    <option key={sp.species_id} value={sp.species_id}>
                      {sp.species_id} — {sp.canonical_name}
                    </option>
                  ))}
                  {(overview?.available_species ?? []).length === 0 && <option value="H2SO4">H2SO4</option>}
                </select>
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Concentration (%)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiConcPct}
                  onInput={(e) => setWiConcPct((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Temp (°C)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiTempC}
                  onInput={(e) => setWiTempC((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Primary Material</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiMaterial}
                  onInput={(e) => setWiMaterial((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Window Shield (optional)</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiShield}
                  placeholder="IEC_60371_MICA_SHIELD"
                  onInput={(e) => setWiShield((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Liner mm (optional)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiLinerMm}
                  placeholder="e.g. 0.8 or 2.5"
                  onInput={(e) => setWiLinerMm((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
            </>
          )}

          {whatIfMode === "BORE_AND_FLANGE" && (
            <>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Nominal DN</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiDn}
                  onInput={(e) => setWiDn((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Buyer Standard</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiBuyerStd}
                  onInput={(e) => setWiBuyerStd((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Buyer Rating</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiBuyerRating}
                  onInput={(e) => setWiBuyerRating((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Pipe Schedule (blank=Hold)</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiSchedule}
                  placeholder="SCH_80 / SCH_40 / blank"
                  onInput={(e) => setWiSchedule((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Fluid SG</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiSg}
                  onInput={(e) => setWiSg((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
            </>
          )}

          {whatIfMode === "STATUTORY_COMPLIANCE" && (
            <>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Jurisdiction</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiStatJur}
                  onInput={(e) => setWiStatJur((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Medium</span>
                <select
                  class="ap-input"
                  value={wiStatMedium}
                  onChange={(e) => setWiStatMedium((e.target as HTMLSelectElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                >
                  <option value="GAS_VAPOUR_G">GAS_VAPOUR_G</option>
                  <option value="COMBUSTIBLE_DUST_D">COMBUSTIBLE_DUST_D</option>
                  <option value="STEAM_PRESSURE_VESSEL">STEAM_PRESSURE_VESSEL</option>
                </select>
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Named Gas (optional)</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiNamedGas}
                  placeholder="HYDROGEN / ACETYLENE"
                  onInput={(e) => setWiNamedGas((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Temp Class</span>
                <input
                  type="text"
                  class="ap-input"
                  value={wiTempClass}
                  onInput={(e) => setWiTempClass((e.target as HTMLInputElement).value.toUpperCase())}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ fontSize: "11.5px", color: "#424245", display: "flex", flexDirection: "column", gap: "3px" }}>
                <span>Process Neck °C</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={wiNeckTempC}
                  onInput={(e) => setWiNeckTempC((e.target as HTMLInputElement).value)}
                  style={{ padding: "5px 8px", fontSize: "12px", background: "#FFFFFF" }}
                />
              </label>
            </>
          )}

          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            data-testid="run-safety-what-if-btn"
            disabled={whatIfBusy}
            onClick={() => void handleRunWhatIf()}
          >
            {whatIfBusy ? "Evaluating…" : "Evaluate What-If"}
          </button>
        </div>

        {/* Structured Verdict Output */}
        {(whatIfResult || whatIfError) && (
          <div
            data-testid="safety-what-if-verdict"
            style={{
              marginTop: "12px",
              padding: "13px 16px",
              borderRadius: "10px",
              border: `1px solid ${whatIfError ? "#FCA5A5" : "rgba(0,0,0,0.10)"}`,
              background: whatIfError ? "#FEF2F2" : "#FFFFFF",
              fontSize: "12.5px",
              display: "flex",
              flexDirection: "column",
              gap: "8px",
            }}
          >
            {whatIfError && (
              <div style={{ color: "#B91C1C", display: "flex", alignItems: "center", gap: "6px" }}>
                <AlertIcon size={14} />
                <span>{whatIfError}</span>
              </div>
            )}
            {whatIfResult && whatIfResult.pt_verdict && (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                  <strong>
                    P-T Verdict ({whatIfResult.family_code}): {whatIfResult.pt_verdict.status}
                  </strong>
                  <span>
                    Effective MAWP: <strong>{whatIfResult.pt_verdict.effective_p_max_bar_g ?? "ABSTAIN"}</strong> bar_g · Z1 Cap:{" "}
                    <strong>{whatIfResult.pt_verdict.effective_z1_t_max_c ?? "—"} °C</strong>
                    {whatIfResult.pt_verdict.effective_z2_t_max_c
                      ? ` · Z2 Neck Cap: ${whatIfResult.pt_verdict.effective_z2_t_max_c} °C`
                      : ""}
                  </span>
                </div>
                {whatIfResult.pt_verdict.mandatory_modifiers.length > 0 && (
                  <div style={{ color: "#0071E3" }}>
                    Mandatory Modifiers: <strong>{whatIfResult.pt_verdict.mandatory_modifiers.join(", ")}</strong>
                  </div>
                )}
                {whatIfResult.pt_verdict.bottlenecks.map((b, i) => (
                  <div key={i} style={{ color: "#B91C1C", display: "flex", alignItems: "center", gap: "6px" }}>
                    <AlertIcon size={13} />
                    <span>
                      [{b.governing_source} · {b.blame_code}] {b.detail} ({b.observed_value} vs {b.allowed_limit})
                    </span>
                  </div>
                ))}
              </>
            )}

            {whatIfResult && whatIfResult.corrosion_verdict && (
              <>
                <div>
                  <strong>
                    2D Wetted Vector Verdict ({whatIfResult.family_code}): {whatIfResult.corrosion_verdict.overall_verdict}
                  </strong>
                </div>
                {whatIfResult.corrosion_verdict.role_results.map((r, i) => (
                  <div
                    key={i}
                    style={{
                      color: r.verdict_state === "INCOMPATIBLE_VETO" ? "#B91C1C" : "#424245",
                    }}
                  >
                    • <strong>{r.wetted_role}</strong> ({r.evaluated_material_code}): {r.verdict_state} — {r.degradation_mechanism} (
                    {r.citation_ref})
                    {r.legal_upgrade_targets.length > 0
                      ? ` · Legal Upgrades: ${r.legal_upgrade_targets.join(" / ")}`
                      : ""}
                  </div>
                ))}
              </>
            )}

            {whatIfResult && whatIfResult.clearance_verdict && (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                  <strong>
                    Clearance Verdict ({whatIfResult.family_code}): {whatIfResult.clearance_verdict.attention} (
                    {whatIfResult.clearance_verdict.modality})
                  </strong>
                  <span>
                    Throat ID: <strong>{whatIfResult.clearance_verdict.effective_throat_id_mm ?? "—"} mm</strong> vs Required:{" "}
                    <strong>{whatIfResult.clearance_verdict.required_throat_id_mm} mm</strong> (Margin:{" "}
                    {whatIfResult.clearance_verdict.radial_clearance_margin_mm ?? "—"} mm)
                  </span>
                </div>
                <div style={{ color: whatIfResult.clearance_verdict.passed ? "#424245" : "#B91C1C" }}>
                  {whatIfResult.clearance_verdict.detail}
                </div>
                {whatIfResult.clearance_verdict.remedies.map((rem, i) => (
                  <div key={i} style={{ color: "#15803D" }}>
                    Tier {rem.tier_rank} [{rem.remedy_kind} → <strong>{rem.target_code}</strong>]: {rem.engineering_instruction}
                  </div>
                ))}
              </>
            )}

            {whatIfResult && whatIfResult.statutory_verdict && (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                  <strong>
                    Statutory Verdict ({whatIfResult.family_code}): {whatIfResult.statutory_verdict.attention}
                  </strong>
                  <span>Evidence State: {whatIfResult.statutory_verdict.evidence_state}</span>
                </div>
                {whatIfResult.statutory_verdict.promoted_ibr_cousin_families.length > 0 && (
                  <div style={{ color: "#0071E3" }}>
                    Promoted Boiler Cousin Families:{" "}
                    <strong>{whatIfResult.statutory_verdict.promoted_ibr_cousin_families.join(", ")}</strong>
                  </div>
                )}
                {whatIfResult.statutory_verdict.mandatory_gland_tokens.length > 0 && (
                  <div style={{ color: "#15803D" }}>
                    Mandatory Certified Glands:{" "}
                    <strong>{whatIfResult.statutory_verdict.mandatory_gland_tokens.join(", ")}</strong>
                  </div>
                )}
                {whatIfResult.statutory_verdict.requires_safe_area_is_barrier && (
                  <div style={{ color: "#15803D" }}>
                    Mandatory Safe-Area Intrinsic Safety Barrier Required (MUST_ATTACH).
                  </div>
                )}
                <div style={{ color: whatIfResult.statutory_verdict.admissible ? "#424245" : "#B91C1C" }}>
                  {whatIfResult.statutory_verdict.detail}
                </div>
                {whatIfResult.statutory_verdict.witness_notes.map((n, i) => (
                  <div key={i} style={{ color: "#424245" }}>
                    • {n}
                  </div>
                ))}
              </>
            )}
          </div>
        )}
      </section>
      )}

      {onProveAndStageNormativeDraft &&
        onImportNormativeReferenceSheet &&
        onSealNormativeDraft && (
          <NormativeStandardsAuthoringDrawer
            open={authoringDrawerOpen}
            availablePacks={resolvedPackChoices}
            drafts={normativeDrafts}
            canStewardAuthor={canStewardAuthor || canSafetyApprove}
            canSafetyApprove={canSafetyApprove}
            currentPrincipalOid={currentPrincipalOid}
            busy={busyAction === "normative-studio"}
            lastProofReceipt={lastNormativeProofReceipt}
            onClose={() => setAuthoringDrawerOpen(false)}
            onProveAndStageDraft={async (params) => {
              setBusyAction("normative-studio");
              try {
                await onProveAndStageNormativeDraft(params);
              } finally {
                setBusyAction(null);
              }
            }}
            onImportReferenceSheet={async (params) => {
              setBusyAction("normative-studio");
              try {
                return await onImportNormativeReferenceSheet(params);
              } finally {
                setBusyAction(null);
              }
            }}
            onEvaluateWhatIfPreview={onEvaluateWhatIf}
            onSealStagedDraft={async (params) => {
              setBusyAction("normative-studio");
              try {
                await onSealNormativeDraft(params);
                setAuthoringDrawerOpen(false);
              } finally {
                setBusyAction(null);
              }
            }}
          />
        )}
    </div>
  );
}

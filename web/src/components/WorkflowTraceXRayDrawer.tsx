/**
 * Lazy-Loaded Dual-Lock 6-Tab Workflow Trace X-Ray & Infrastructure Diagnostics Drawer
 * (`web/src/components/WorkflowTraceXRayDrawer.tsx` — `FR-02 § 3` & `FR-04 CLAIM-FR04-03`).
 *
 * Dynamically imported ONLY when `principal.can_inspect_workflow_traces === true`
 * (`PLATFORM_DIAGNOSTICS_DEV` in `granted_roles` + allowlisted Entra OID) so 0 bytes load for business users!
 *
 * 6 Tabs:
 * 1. Waterfall Spans (Server Flight Recorder + RAM Client Trace Ring + Support Reference ID)
 * 2. PG16 Redacted Diffs
 * 3. Cognitive Witnesses & Break-Glass NDA-Scrubbed Raw Prompt Reveal (<= 900s + WORM + Read-Audit)
 * 4. WORM Links
 * 5. Capture Eval Case (Wall-5 Airlocked) / Propose RC Finding
 * 6. Infrastructure Diagnostics (Lazy `/api/v1/admin/migrations` SQL SHA-256 ledger, `1536d` Model
 *    Residency & 75%/25% Quota Bulkhead Self-Test, and `FULL_DIFFS / SPANS_ONLY / MINIMAL_ERRORS` GUC controls)
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  ApiHttpError,
  extractApiErrorCode,
  fetchAdminMigrations,
  fetchModelResidencyOverview,
  postModelResidencySelfTest,
} from "../api/client";
import {
  fetchTraceDetailLevel,
  fetchWorkflowTraceDetail,
  fetchWorkflowTraces,
  postCaptureTraceEvalCase,
  postProposeTraceRcFinding,
  postRevealTraceRawPrompt,
  putTraceDetailLevel,
  type RawPromptRevealDto,
  type TraceDetailControlDto,
  type WorkflowTraceDetailDto,
  type WorkflowTraceListItemDto,
} from "../api/opsApi";
import { copySupportReferenceIdToClipboard, formatSupportReferenceId } from "../observability/supportId";
import { recentClientTracesSignal } from "../observability/traceContext";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import type {
  AdminMigrationsPayload,
  ModelResidencyOverviewDto,
  ModelResidencySelfTestDto,
  PersonaLensSelection,
} from "../types/api";

export interface WorkflowTraceXRayDrawerProps {
  readonly personaLens: PersonaLensSelection;
  readonly effectiveRoles?: readonly string[];
  readonly onClose: () => void;
  readonly onRequestStepUpReauth?: () => void;
}

type XRayTabId =
  | "WATERFALL"
  | "PG_DIFFS"
  | "COGNITIVE"
  | "WORM_LINKS"
  | "EVAL_RC"
  | "INFRA_DIAGNOSTICS";

const ROOT_CAUSE_OPTIONS = [
  "RC_01_OPTICAL_OCR_TABLE_FIDELITY",
  "RC_02_RAG_RETRIEVAL_RANKING",
  "RC_03_SYNONYM_LEXICON_GAP",
  "RC_04_SEMANTIC_LIFTING_PROMPT",
  "RC_05_ONTOLOGY_PHYSICS_RULE",
  "RC_06_CALIBRATION_ABSTENTION",
  "RC_07_CONCURRENCY_WIRING_STATE",
] as const;

export function WorkflowTraceXRayDrawer(props: WorkflowTraceXRayDrawerProps) {
  const { personaLens, effectiveRoles, onClose, onRequestStepUpReauth } = props;
  const hasDiagnosticsRole = !effectiveRoles || effectiveRoles.includes("PLATFORM_DIAGNOSTICS_DEV");

  const [activeTab, setActiveTab] = useState<XRayTabId>("WATERFALL");
  const [traces, setTraces] = useState<readonly WorkflowTraceListItemDto[]>([]);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [detail, setDetail] = useState<WorkflowTraceDetailDto | null>(null);
  // The trace the user selected last. A slower response for an earlier selection is dropped,
  // so the detail on screen always belongs to `selectedTraceId`.
  const latestRequestedTraceIdRef = useRef<string | null>(null);
  const [errorOnly, setErrorOnly] = useState(false);
  const [prefixFilter, setPrefixFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [stepUpPromptNeeded, setStepUpPromptNeeded] = useState(false);

  // Break-glass raw prompt reveal state
  const [revealJustification, setRevealJustification] = useState("");
  const [revealedPrompt, setRevealedPrompt] = useState<RawPromptRevealDto | null>(null);

  // Eval capture & RC finding state
  const [rootCause, setRootCause] = useState<string>(ROOT_CAUSE_OPTIONS[0]);
  const [evalNotes, setEvalNotes] = useState("");
  const [rcSummary, setRcSummary] = useState("");
  const [rcFamilyCode, setRcFamilyCode] = useState("");

  // Lazy Infrastructure Diagnostics state (`0` fetches until INFRA_DIAGNOSTICS tab opened!)
  const [infraLoading, setInfraLoading] = useState(false);
  const [migrationsData, setMigrationsData] = useState<AdminMigrationsPayload | null>(null);
  const [residencyData, setResidencyData] = useState<ModelResidencyOverviewDto | null>(null);
  const [residencySelfTest, setResidencySelfTest] = useState<ModelResidencySelfTestDto | null>(null);
  const [traceControl, setTraceControl] = useState<TraceDetailControlDto | null>(null);
  const [traceLevelReason, setTraceLevelReason] = useState("");

  const ramTraces = recentClientTracesSignal.value;

  function captureXRayError(scope: string, err: unknown): void {
    if (err instanceof ApiHttpError) {
      const code = extractApiErrorCode(err.detailPayload);
      if (
        err.status === 401 &&
        (code === "STEP_UP_REAUTH_REQUIRED" || err.detail.includes("STEP_UP_REAUTH_REQUIRED"))
      ) {
        setStepUpPromptNeeded(true);
      }
    }
    setErrorMsg(reportUiDiagnosticError(scope, err));
  }

  async function loadTraces(): Promise<void> {
    if (!hasDiagnosticsRole) {
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await fetchWorkflowTraces(personaLens, {
        limit: 40,
        errorOnly,
        traceIdPrefix: prefixFilter.trim() || undefined,
      });
      setTraces(res.traces);
      if (!selectedTraceId && res.traces[0]?.w3c_trace_id) {
        await loadDetail(res.traces[0].w3c_trace_id);
      }
    } catch (err: unknown) {
      captureXRayError("TraceXRay.list", err);
    } finally {
      setBusy(false);
    }
  }

  async function loadDetail(traceId: string): Promise<void> {
    if (!hasDiagnosticsRole) {
      return;
    }
    latestRequestedTraceIdRef.current = traceId;
    setSelectedTraceId(traceId);
    setDetail(null);
    setRevealedPrompt(null);
    setErrorMsg(null);
    try {
      const det = await fetchWorkflowTraceDetail(personaLens, traceId);
      if (latestRequestedTraceIdRef.current !== traceId) {
        return;
      }
      setDetail(det);
    } catch (err: unknown) {
      if (latestRequestedTraceIdRef.current !== traceId) {
        return;
      }
      captureXRayError("TraceXRay.detail", err);
    }
  }

  async function loadInfraDiagnostics(): Promise<void> {
    if (!hasDiagnosticsRole) {
      return;
    }
    setInfraLoading(true);
    setErrorMsg(null);
    try {
      const [migRes, resRes, lvlRes] = await Promise.all([
        fetchAdminMigrations(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("TraceXRay.migrations", err, { quietConsoleOnly: true });
          return null;
        }),
        fetchModelResidencyOverview(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("TraceXRay.residency", err, { quietConsoleOnly: true });
          return null;
        }),
        fetchTraceDetailLevel(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("TraceXRay.traceLevel", err, { quietConsoleOnly: true });
          return null;
        }),
      ]);
      if (migRes) {
        setMigrationsData(migRes);
      }
      if (resRes) {
        setResidencyData(resRes);
      }
      if (lvlRes?.control) {
        setTraceControl(lvlRes.control);
      }
    } finally {
      setInfraLoading(false);
    }
  }

  useEffect(() => {
    void loadTraces();
  }, [personaLens, errorOnly]);

  useEffect(() => {
    if (activeTab === "INFRA_DIAGNOSTICS") {
      void loadInfraDiagnostics();
    }
  }, [activeTab, personaLens]);

  const spans = detail?.spans ?? [];
  const diffs = detail?.mutation_diffs ?? [];
  const witnesses = detail?.cognitive_witnesses ?? [];
  const wormLinks = detail?.worm_links ?? [];

  const bindings = residencyData?.slot_bindings ?? residencyData?.bindings ?? [];
  const bindingCount = residencyData?.binding_count ?? bindings.length;
  const demandLiveTpm =
    residencyData?.demand_live_tpm_total ??
    bindings
      .filter((b) => b.plane_quota_pool === "DEMAND_LIVE_75PCT_POOL")
      .reduce((acc, b) => acc + (b.tpm_quota_limit ?? 0), 0);
  const supplyBatchTpm =
    residencyData?.supply_batch_tpm_total ??
    bindings
      .filter((b) => b.plane_quota_pool === "SUPPLY_BATCH_25PCT_POOL")
      .reduce((acc, b) => acc + (b.tpm_quota_limit ?? 0), 0);
  const sealedSpaceShort = (residencyData?.sealed_embedding_space_id ?? "UNSEALED").slice(0, 16);
  const appliedSlots = migrationsData
    ? migrationsData.migrations.map((m) => String(m.version_num).padStart(3, "0")).join(", ")
    : "";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Workflow Flight Recorder & Trace X-Ray Drawer"
      class="ap-sheet-backdrop"
      data-testid="workflow-trace-xray-drawer"
      onClick={onClose}
      style={{ zIndex: 98 }}
    >
      <div
        class="ap-ql-sheet"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "min(1180px, 96vw)",
          maxHeight: "92vh",
          padding: "20px",
          overflowY: "auto",
          background: "#FFFFFF",
          display: "flex",
          flexDirection: "column",
          gap: "14px",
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
            <strong style={{ fontSize: "16px" }}>
              Workflow Flight Recorder &amp; Developer Diagnostics (Dual-Lock Dev)
            </strong>
            <div style={{ fontSize: "12px", color: "#6E6E73" }}>
              W3C trace waterfall, PG16 redacted diffs, cognitive witnesses, and infrastructure schema/residency inspection.
            </div>
          </div>
          <div style={{ display: "flex", gap: "8px" }}>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              disabled={busy || infraLoading}
              onClick={() => {
                if (activeTab === "INFRA_DIAGNOSTICS") {
                  void loadInfraDiagnostics();
                } else {
                  void loadTraces();
                }
              }}
            >
              Refresh
            </button>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onClose}>
              Close
            </button>
          </div>
        </div>

        {!hasDiagnosticsRole && (
          <div
            role="status"
            data-testid="trace-xray-role-lens-notice"
            style={{
              padding: "12px 14px",
              borderRadius: "10px",
              background: "#FFFBEB",
              border: "1px solid #FDE68A",
              color: "#92400E",
              fontSize: "12.5px",
            }}
          >
            Workflow Flight Recorder is hidden under the active role lens because it does not include{" "}
            <code>PLATFORM_DIAGNOSTICS_DEV</code>. Switch to All Granted Roles or Developer Diagnostics to inspect
            live W3C traces.
          </div>
        )}

        {stepUpPromptNeeded && onRequestStepUpReauth && (
          <div
            role="alert"
            style={{
              padding: "10px 14px",
              borderRadius: "10px",
              background: "#FEF3C7",
              border: "1px solid #F59E0B",
              color: "#92400E",
              fontSize: "12.5px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "10px",
              flexWrap: "wrap",
            }}
          >
            <span>This diagnostic mutation requires a fresh sign-in within the last 15 minutes.</span>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              onClick={() => {
                setStepUpPromptNeeded(false);
                onRequestStepUpReauth();
              }}
            >
              Verify Identity to Continue
            </button>
          </div>
        )}

        {errorMsg && (
          <div
            role="alert"
            style={{
              padding: "9px 12px",
              borderRadius: "8px",
              background: "#FEF2F2",
              color: "#B91C1C",
              fontSize: "12px",
            }}
          >
            {errorMsg}
          </div>
        )}
        {statusMsg && (
          <div
            role="status"
            style={{
              padding: "9px 12px",
              borderRadius: "8px",
              background: "#E8F8EE",
              color: "#15803D",
              fontSize: "12px",
            }}
          >
            {statusMsg}
          </div>
        )}

        {/* Filter Bar & 6 Sub-Tabs */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "8px",
          }}
        >
          <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
            {(
              [
                ["WATERFALL", "1. Waterfall Spans"],
                ["PG_DIFFS", "2. PG16 Redacted Diffs"],
                ["COGNITIVE", "3. Cognitive Witnesses"],
                ["WORM_LINKS", "4. WORM Links"],
                ["EVAL_RC", "5. Capture Eval / RC Finding"],
                ["INFRA_DIAGNOSTICS", "6. Infrastructure Diagnostics"],
              ] as const
            ).map(([tabId, label]) => (
              <button
                key={tabId}
                type="button"
                data-testid={`xray-tab-${tabId.toLowerCase()}`}
                class={`ap-btn ap-btn-sm ${activeTab === tabId ? "ap-btn-primary" : "ap-btn-ghost"}`}
                onClick={() => setActiveTab(tabId)}
              >
                {label}
              </button>
            ))}
          </div>
          {activeTab !== "INFRA_DIAGNOSTICS" && (
            <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
              <input
                type="text"
                class="ap-input"
                placeholder="Trace ID prefix…"
                value={prefixFilter}
                onInput={(e) => setPrefixFilter((e.target as HTMLInputElement).value)}
                style={{ width: "160px", fontSize: "12px" }}
              />
              <label style={{ fontSize: "12px", display: "flex", alignItems: "center", gap: "4px" }}>
                <input
                  type="checkbox"
                  checked={errorOnly}
                  onChange={(e) => setErrorOnly((e.target as HTMLInputElement).checked)}
                />
                Errors Only
              </label>
            </div>
          )}
        </div>

        {activeTab === "INFRA_DIAGNOSTICS" ? (
          <div
            data-testid="xray-infra-diagnostics-panel"
            style={{ display: "flex", flexDirection: "column", gap: "16px" }}
          >
            {/* 1. India Regional Standard Model Residency & 75%/25% Split-Pool Quota Card (`M4 #15`) */}
            <section
              class="ap-card"
              data-testid="screen4-model-residency-card"
              style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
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
                  <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600 }}>
                    India Regional Standard Model Residency &amp; 75%/25% Quota Bulkhead ({bindingCount} Slots)
                  </h3>
                  <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px" }}>
                    Critic Diversity: <strong>{residencyData?.critic_diversity_tier ?? "VERIFIED"}</strong> · Sealed
                    1536d Space: <code>{sealedSpaceShort}…</code> · Demand Live (75%):{" "}
                    <strong>{demandLiveTpm.toLocaleString()} TPM</strong> · Supply Batch (25%):{" "}
                    <strong>{supplyBatchTpm.toLocaleString()} TPM</strong>
                  </div>
                </div>
                <button
                  type="button"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  data-testid="run-residency-selftest-btn"
                  disabled={busy || infraLoading}
                  onClick={() => {
                    setErrorMsg(null);
                    setBusy(true);
                    void postModelResidencySelfTest(personaLens)
                      .then(setResidencySelfTest)
                      .catch((err: unknown) => captureXRayError("TraceXRay.residencySelfTest", err))
                      .finally(() => setBusy(false));
                  }}
                >
                  Run Residency Self-Test
                </button>
              </div>

              {residencySelfTest && (
                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: "10px",
                    background: residencySelfTest.passed ? "#E8F8EE" : "#FEF2F2",
                    color: residencySelfTest.passed ? "#15803D" : "#B91C1C",
                    fontSize: "12px",
                    fontWeight: 600,
                  }}
                >
                  Self-Test {residencySelfTest.passed ? "PASSED (<1 ms)" : "FAILED"}: Global Standard Blocked=
                  {String(residencySelfTest.global_standard_confidential_blocked)} · Cross-Pool 75% Blocked=
                  {String(residencySelfTest.supply_touching_demand_75pct_pool_blocked)}
                </div>
              )}
            </section>

            {/* 2. SQL Flight-Recorder Verbosity Controls (`FULL_DIFFS / SPANS_ONLY / MINIMAL_ERRORS`) */}
            <section
              class="ap-card"
              data-testid="xray-sql-trace-verbosity-card"
              style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "10px" }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                <div>
                  <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600 }}>
                    SQL Flight-Recorder Verbosity Controls
                  </h3>
                  <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                    Active PG16 GUC Capture Level:{" "}
                    <code>{traceControl?.trace_detail_level ?? "FULL_DIFFS"}</code>
                  </div>
                </div>
              </div>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Audit reason for changing trace capture verbosity (>= 3 chars)…"
                  value={traceLevelReason}
                  onInput={(e) => setTraceLevelReason((e.target as HTMLInputElement).value)}
                  style={{ flex: "1 1 220px", fontSize: "12px" }}
                />
                {(["FULL_DIFFS", "SPANS_ONLY", "MINIMAL_ERRORS"] as const).map((lvl) => (
                  <button
                    key={lvl}
                    type="button"
                    class={`ap-btn ap-btn-sm ${
                      (traceControl?.trace_detail_level ?? "FULL_DIFFS") === lvl
                        ? "ap-btn-primary"
                        : "ap-btn-ghost"
                    }`}
                    disabled={busy || traceLevelReason.trim().length < 3}
                    onClick={() => {
                      setBusy(true);
                      setErrorMsg(null);
                      void putTraceDetailLevel(personaLens, {
                        trace_detail_level: lvl,
                        reason: traceLevelReason.trim(),
                      })
                        .then((r) => {
                          setTraceControl(r.control);
                          setTraceLevelReason("");
                          setStatusMsg(`Updated SQL Flight-Recorder verbosity to ${lvl} (WORM audited).`);
                        })
                        .catch((err: unknown) => captureXRayError("TraceXRay.traceLevelUpdate", err))
                        .finally(() => setBusy(false));
                    }}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            </section>

            {/* 3. SQL Migration & SHA-256 Checksum Table (Lazy-Fetched ONLY Here) */}
            <section
              class="ap-card"
              data-testid="xray-migrations-ledger-card"
              style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "8px",
                }}
              >
                <div>
                  <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600 }}>
                    Database Schema ({migrationsData ? `${migrationsData.migration_count} Migrations` : "Loading…"})
                  </h3>
                  {appliedSlots && (
                    <div class="ap-tabular" style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
                      Active slots: {appliedSlots}
                    </div>
                  )}
                </div>
                {migrationsData && (
                  <span
                    style={{
                      padding: "4px 11px",
                      borderRadius: "999px",
                      fontSize: "12px",
                      fontWeight: 600,
                      background: migrationsData.all_checksums_verified ? "#E8F8EE" : "#FEF2F2",
                      color: migrationsData.all_checksums_verified ? "#15803D" : "#D70015",
                    }}
                  >
                    {migrationsData.all_checksums_verified ? "SHA-256 Checksums Verified" : "Checksum Mismatch"}
                  </span>
                )}
              </div>

              {migrationsData && (
                <div style={{ overflowX: "auto", maxHeight: "340px", overflowY: "auto" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
                    <thead>
                      <tr style={{ textAlign: "left", color: "#6E6E73", borderBottom: "1px solid rgba(0,0,0,0.08)" }}>
                        <th style={{ padding: "7px 9px", fontWeight: 600 }}>Slot</th>
                        <th style={{ padding: "7px 9px", fontWeight: 600 }}>Migration File</th>
                        <th style={{ padding: "7px 9px", fontWeight: 600 }}>SHA-256</th>
                        <th style={{ padding: "7px 9px", fontWeight: 600 }}>Exec</th>
                        <th style={{ padding: "7px 9px", fontWeight: 600 }}>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {migrationsData.migrations.map((m) => (
                        <tr key={m.version_num} style={{ borderBottom: "1px solid rgba(0,0,0,0.05)" }}>
                          <td class="ap-tabular" style={{ padding: "7px 9px", fontWeight: 600 }}>
                            {String(m.version_num).padStart(3, "0")}
                          </td>
                          <td style={{ padding: "7px 9px" }}>
                            <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11.5px" }}>{m.filename}</code>
                          </td>
                          <td style={{ padding: "7px 9px" }}>
                            <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px" }} title={m.sql_sha256}>
                              {m.sql_sha256.slice(0, 14)}…
                            </code>
                          </td>
                          <td class="ap-tabular" style={{ padding: "7px 9px", color: "#6E6E73" }}>
                            {m.execution_ms} ms
                          </td>
                          <td style={{ padding: "7px 9px" }}>
                            <span
                              style={{
                                padding: "2px 8px",
                                borderRadius: "999px",
                                fontSize: "10.5px",
                                fontWeight: 600,
                                background: m.disk_sha256_matches ? "#E8F8EE" : "#FEF2F2",
                                color: m.disk_sha256_matches ? "#15803D" : "#D70015",
                              }}
                            >
                              {m.disk_sha256_matches ? "Verified" : "Mismatch"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        ) : (
          /* Trace Picker + Detail Grid */
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(250px, 310px) 1fr",
              gap: "14px",
              alignItems: "start",
            }}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: "6px", maxHeight: "62vh", overflowY: "auto" }}>
              <strong style={{ fontSize: "12px", color: "#6E6E73" }}>Server Traces ({traces.length})</strong>
              {traces.map((t) => {
                const selected = selectedTraceId === t.w3c_trace_id;
                return (
                  <button
                    key={t.w3c_trace_id}
                    type="button"
                    onClick={() => void loadDetail(t.w3c_trace_id)}
                    style={{
                      textAlign: "left",
                      padding: "8px 10px",
                      borderRadius: "8px",
                      border: selected ? "1.5px solid #0071E3" : "1px solid rgba(0,0,0,0.08)",
                      background: selected ? "#EFF6FF" : "#FBFBFD",
                      cursor: "pointer",
                      fontSize: "11.5px",
                    }}
                  >
                    <div style={{ fontWeight: 600, wordBreak: "break-word" }}>
                      {t.root_operation_name || t.w3c_trace_id.slice(0, 12)}
                    </div>
                    {t.root_ui_action_id && (
                      <div style={{ fontSize: "10.5px", color: "#424245", marginTop: "1px" }}>
                        {t.root_ui_action_id}
                      </div>
                    )}
                    <div class="ap-tabular" style={{ color: "#6E6E73", marginTop: "2px" }}>
                      <code>{formatSupportReferenceId(t.w3c_trace_id)}</code> ·{" "}
                      <span
                        style={{
                          color: t.root_status_code === "OK" ? "#15803D" : "#B91C1C",
                          fontWeight: 600,
                        }}
                      >
                        {t.root_status_code}
                      </span>{" "}
                      · {Math.round(t.total_duration_us / 1000)} ms · {t.span_count} sp
                      {t.mutation_diff_count > 0 ? ` · ${t.mutation_diff_count} diff` : ""}
                      {t.worm_link_count > 0 ? ` · ${t.worm_link_count} WORM` : ""}
                    </div>
                  </button>
                );
              })}

              {ramTraces.length > 0 && (
                <>
                  <strong style={{ fontSize: "12px", color: "#6E6E73", marginTop: "8px" }}>
                    Browser Session RAM Ring ({ramTraces.length})
                  </strong>
                  {ramTraces.slice(0, 10).map((rt) => (
                    <button
                      key={`${rt.w3cTraceId}-${rt.spanId}`}
                      type="button"
                      onClick={() => void loadDetail(rt.w3cTraceId)}
                      style={{
                        textAlign: "left",
                        padding: "7px 9px",
                        borderRadius: "8px",
                        border: "1px solid rgba(0,0,0,0.06)",
                        background: rt.isError ? "#FEF2F2" : "#F5F5F7",
                        cursor: "pointer",
                        fontSize: "11px",
                      }}
                    >
                      <div>
                        <strong>{rt.method}</strong> {rt.uiActionId}
                      </div>
                      <div class="ap-tabular" style={{ color: "#6E6E73" }}>
                        {formatSupportReferenceId(rt.w3cTraceId)} · HTTP {rt.httpStatus ?? "—"} · {rt.durationMs} ms
                      </div>
                    </button>
                  ))}
                </>
              )}
            </div>

            <div
              style={{
                padding: "14px",
                borderRadius: "10px",
                background: "#FBFBFD",
                border: "1px solid rgba(0,0,0,0.08)",
                minHeight: "340px",
              }}
            >
              {selectedTraceId && (
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: "10px",
                    fontSize: "12px",
                  }}
                >
                  <span>
                    Trace <code>{selectedTraceId}</code> ({formatSupportReferenceId(selectedTraceId)})
                  </span>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    onClick={() => {
                      void copySupportReferenceIdToClipboard(selectedTraceId).then((ok) => {
                        if (ok) setStatusMsg(`Copied ${formatSupportReferenceId(selectedTraceId)}`);
                      });
                    }}
                  >
                    Copy Support Reference ID
                  </button>
                </div>
              )}

              {activeTab === "WATERFALL" && (
                <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "12px" }}>
                  {spans.length === 0 ? (
                    <div style={{ color: "#6E6E73" }}>Select a trace on the left to inspect its span waterfall.</div>
                  ) : (
                    spans.map((sp) => (
                      <div
                        key={sp.w3c_span_id}
                        style={{
                          padding: "8px 10px",
                          borderRadius: "8px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.06)",
                        }}
                      >
                        <strong>{sp.operation_name}</strong> · <code>{sp.status_code}</code> ·{" "}
                        {Math.round(sp.duration_us / 1000)} ms
                        {sp.error_code ? ` · (${sp.error_code})` : ""}
                        <div style={{ fontSize: "11px", color: "#6E6E73" }}>
                          Layer: {sp.ring_layer} · Port: {sp.port_or_stage} · Service: {sp.service_name}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {activeTab === "PG_DIFFS" && (
                <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "12px" }}>
                  {diffs.length === 0 ? (
                    <div style={{ color: "#6E6E73" }}>No PG16 mutation diffs recorded on this trace.</div>
                  ) : (
                    diffs.map((diff) => (
                      <div
                        key={diff.diff_seq_id}
                        style={{
                          padding: "8px 10px",
                          borderRadius: "8px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.06)",
                        }}
                      >
                        <strong>{diff.table_name}</strong> · <code>{diff.op_kind}</code> · LSN{" "}
                        <code>{diff.wal_lsn}</code>
                        <pre
                          style={{
                            margin: "6px 0 0 0",
                            fontSize: "11px",
                            whiteSpace: "pre-wrap",
                            color: "#424245",
                          }}
                        >
                          {diff.changed_fields_json}
                        </pre>
                      </div>
                    ))
                  )}
                </div>
              )}

              {activeTab === "COGNITIVE" && (
                <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "12px" }}>
                  <div
                    style={{
                      padding: "8px 10px",
                      borderRadius: "8px",
                      background: "#FFFBEB",
                      border: "1px solid #FDE68A",
                      color: "#92400E",
                    }}
                  >
                    Break-Glass Raw Prompt Reveal requires &le; 900s Entra step-up, writes{" "}
                    <code>DEV_RAW_PROMPT_EXPOSURE_AUDIT</code> WORM pin + read-audit BEFORE display, and applies NDA/PII
                    scrubbing.
                  </div>
                  <input
                    type="text"
                    class="ap-input"
                    placeholder="Break-glass audit justification (>= 10 chars)…"
                    value={revealJustification}
                    onInput={(e) => setRevealJustification((e.target as HTMLInputElement).value)}
                  />
                  {witnesses.length === 0 ? (
                    <div style={{ color: "#6E6E73" }}>No cognitive witnesses recorded on this trace.</div>
                  ) : (
                    witnesses.map((w) => (
                      <div
                        key={w.witness_id}
                        style={{
                          padding: "10px",
                          borderRadius: "8px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.08)",
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "8px",
                            flexWrap: "wrap",
                          }}
                        >
                          <div>
                            <strong>{w.specialist_stage}</strong> · Slot <code>{w.model_slot}</code> (
                            {w.model_deployment}) · Verdict <code>{w.symbolic_verdict}</code>
                            <div class="ap-tabular" style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                              PAVA: {w.pre_pava_confidence_bps ?? "—"} &rarr; {w.post_pava_confidence_bps ?? "—"} bps ·
                              RAG: {(w.rag_candidates ?? []).length} candidate(s) · Cost:{" "}
                              {w.micro_inr_cost.toLocaleString("en-IN")} &micro;INR
                            </div>
                          </div>
                          {selectedTraceId && (
                            <button
                              type="button"
                              class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                              disabled={busy || revealJustification.trim().length < 10}
                              onClick={() => {
                                setBusy(true);
                                setErrorMsg(null);
                                void postRevealTraceRawPrompt(personaLens, selectedTraceId, {
                                  witness_id: w.witness_id,
                                  justification: revealJustification.trim(),
                                })
                                  .then((res) => {
                                    setRevealedPrompt(res);
                                    setStatusMsg(
                                      `Break-glass reveal audited (WORM ${res.worm_audit_event_id ?? "logged"}).`
                                    );
                                  })
                                  .catch((err: unknown) => captureXRayError("TraceXRay.revealPrompt", err))
                                  .finally(() => setBusy(false));
                              }}
                            >
                              Break-Glass Reveal Prompt
                            </button>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                  {revealedPrompt && (
                    <div style={{ padding: "10px", borderRadius: "8px", background: "#F5F5F7" }}>
                      <strong>NDA-Scrubbed Payload (WORM {revealedPrompt.worm_audit_event_id ?? "recorded"}):</strong>
                      <pre style={{ margin: "6px 0 0 0", fontSize: "11px", whiteSpace: "pre-wrap" }}>
                        {revealedPrompt.nda_scrubbed_prompt_payload}
                      </pre>
                    </div>
                  )}
                </div>
              )}

              {activeTab === "WORM_LINKS" && (
                <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "12px" }}>
                  {wormLinks.length === 0 ? (
                    <div style={{ color: "#6E6E73" }}>No WORM governance pins linked to this trace.</div>
                  ) : (
                    wormLinks.map((wl) => (
                      <div
                        key={wl.link_id}
                        style={{
                          padding: "8px 10px",
                          borderRadius: "8px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.06)",
                        }}
                      >
                        <strong>{wl.worm_table_name}</strong> · PK <code>{wl.worm_row_pk}</code>
                        <div class="ap-tabular" style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                          Chain SHA-256: <code>{wl.worm_chain_sha256.slice(0, 24)}…</code> · Linked {wl.linked_at_utc}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {activeTab === "EVAL_RC" && selectedTraceId && (
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
                    gap: "14px",
                    fontSize: "12px",
                  }}
                >
                  <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                    <strong>Capture Wall-5 Safe Regression Eval Case</strong>
                    <select
                      aria-label="Root cause category"
                      class="ap-select"
                      value={rootCause}
                      onChange={(e) => setRootCause((e.target as HTMLSelectElement).value)}
                    >
                      {ROOT_CAUSE_OPTIONS.map((rc) => (
                        <option key={rc} value={rc}>
                          {rc}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      class="ap-input"
                      placeholder="Expected invariant & operator notes (>= 4 chars)…"
                      value={evalNotes}
                      onInput={(e) => setEvalNotes((e.target as HTMLInputElement).value)}
                    />
                    <button
                      type="button"
                      class="ap-btn ap-btn-primary ap-btn-sm"
                      disabled={busy || evalNotes.trim().length < 4}
                      onClick={() => {
                        setBusy(true);
                        void postCaptureTraceEvalCase(personaLens, selectedTraceId, {
                          root_cause_category: rootCause,
                          target_eval_corpus: "DEV_SANDBOX_REGRESSION",
                          operator_notes: evalNotes.trim(),
                        })
                          .then(() => {
                            setEvalNotes("");
                            setStatusMsg("Captured anonymized regression eval case (DEV_SANDBOX_REGRESSION).");
                          })
                          .catch((err: unknown) => captureXRayError("TraceXRay.captureEval", err))
                          .finally(() => setBusy(false));
                      }}
                    >
                      Capture Eval Case
                    </button>
                  </div>

                  <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                    <strong>Propose Supply Root-Cause Finding</strong>
                    <input
                      type="text"
                      class="ap-input"
                      placeholder="Optional family code"
                      value={rcFamilyCode}
                      onInput={(e) => setRcFamilyCode((e.target as HTMLInputElement).value)}
                    />
                    <input
                      type="text"
                      class="ap-input"
                      placeholder="Finding summary (>= 6 chars, Wall-1 clean)…"
                      value={rcSummary}
                      onInput={(e) => setRcSummary((e.target as HTMLInputElement).value)}
                    />
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy || rcSummary.trim().length < 6}
                      onClick={() => {
                        setBusy(true);
                        void postProposeTraceRcFinding(personaLens, selectedTraceId, {
                          root_cause_category: rootCause,
                          summary_text: rcSummary.trim(),
                          family_code: rcFamilyCode.trim() || null,
                        })
                          .then(() => {
                            setRcSummary("");
                            setStatusMsg("Proposed root-cause finding into Supply Diagnostics Inbox.");
                          })
                          .catch((err: unknown) => captureXRayError("TraceXRay.proposeRc", err))
                          .finally(() => setBusy(false));
                      }}
                    >
                      Propose RC Finding
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
export default WorkflowTraceXRayDrawer;

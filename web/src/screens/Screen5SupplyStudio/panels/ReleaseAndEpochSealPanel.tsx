/**
 * Props-Pure `StaticCartridgeLinker (C1..C8)` & `5`-Leaf Merkle `Epoch E0` Release Panel
 * (`web/src/screens/Screen5SupplyStudio/panels/ReleaseAndEpochSealPanel.tsx` — `CA-11.4` / `CS-2`).
 *
 * Strictly props-pure (`0` client network imports, `0` browser storage, `0` raw HTML, `0` floats).
 */

import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { AlertIcon, CheckCircleIcon, LockIcon, RefreshIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type {
  CanaryEvaluationReceiptDto,
  EpochReleaseOverviewDto,
  EpochSealReceiptDto,
  RecallBlastRadiusReportViewDto,
} from "../../../types/api";
import { PreSealRecallBlastRadiusBanner } from "./PreSealRecallBlastRadiusBanner";

export interface ReleaseAndEpochSealPanelProps {
  overview: EpochReleaseOverviewDto | null;
  lastSealReceipt: EpochSealReceiptDto | null;
  loading: boolean;
  canStewardSeal: boolean;
  canSafetyCosign: boolean;
  isStepUpStale?: boolean;
  onTriggerStepUpReauth?: () => void;
  onJumpToStage?: (stage: 1 | 2 | 3) => void;
  crucibleContent?: ComponentChildren;
  canaryCausalContent?: ComponentChildren;
  recallBlastRadiusReport?: RecallBlastRadiusReportViewDto | null;
  recallAcknowledged?: boolean;
  /** True while the recall preview for the active epoch has not loaded; sealing waits for it. */
  recallPreviewPending?: boolean;
  onRecallAcknowledgementChange?: (checked: boolean) => void;
  onRefreshRecallBlastRadius?: () => void;
  onVerifyCandidateBuild: () => Promise<void>;
  onQuarantineGraphicHolds: () => Promise<void>;
  onResolveGrammarConflict: (ticketId: string) => Promise<void>;
  onCosignSafetyApprover: () => Promise<void>;
  onSealBaselineEpoch: (params: { epochCode?: string | null; rationale?: string }) => Promise<void>;
  onRunAirlockedCanary?: (mode: "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM" | "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC") => Promise<void>;
  onPromoteCanaryEpoch?: (params: { epochCode?: string | null; rationale?: string }) => Promise<void>;
  onToggleFamilyHoldback?: (params: { familyCode: string; holdBack: boolean }) => Promise<void>;
}

function jumpStageForCheck(checkCode: string): { stage: 1 | 2 | 3; label: string } {
  const norm = checkCode.toUpperCase();
  if (norm === "C8") return { stage: 1, label: "Fix in Stage 1 Stationery →" };
  if (norm === "C2" || norm === "C1") return { stage: 1, label: "Fix in Stage 1 Standards →" };
  if (norm === "C5" || norm === "C6") return { stage: 3, label: "Resolve in Stage 3 Inbox →" };
  return { stage: 2, label: "Inspect in Stage 2 →" };
}

export function ReleaseAndEpochSealPanel(props: ReleaseAndEpochSealPanelProps) {
  const {
    overview,
    lastSealReceipt,
    loading,
    canStewardSeal,
    canSafetyCosign,
    isStepUpStale = false,
    onTriggerStepUpReauth,
    onJumpToStage,
    crucibleContent = null,
    canaryCausalContent = null,
    recallBlastRadiusReport = null,
    recallAcknowledged = false,
    recallPreviewPending = false,
    onRecallAcknowledgementChange,
    onRefreshRecallBlastRadius,
    onVerifyCandidateBuild,
    onQuarantineGraphicHolds,
    onResolveGrammarConflict,
    onCosignSafetyApprover,
    onSealBaselineEpoch,
    onRunAirlockedCanary,
    onPromoteCanaryEpoch,
    onToggleFamilyHoldback,
  } = props;

  const [epochCodeDraft, setEpochCodeDraft] = useState<string>("");
  const [rationaleDraft, setRationaleDraft] = useState<string>(
    "Sealed verified 5-Leaf Merkle Baseline Epoch after StaticCartridgeLinker C1..C15 verification pass."
  );
  const [holdbackFamilyDraft, setHoldbackFamilyDraft] = useState<string>("");
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const hasActiveEpoch = Boolean(overview?.active_epoch);
  const linker = overview?.linker_report ?? null;
  const digests = linker?.merkle_digests ?? null;
  const canaryReceipt: CanaryEvaluationReceiptDto | null = overview?.latest_canary_receipt ?? null;
  const quarantinable = overview?.quarantinable_graphic_families ?? [];
  const openStewardConflicts = overview?.open_steward_conflicts ?? [];

  async function runGuarded(actionName: string, fn: () => Promise<void>): Promise<void> {
    setBusyAction(actionName);
    try {
      await fn();
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="release-and-epoch-seal-panel">
      {/* Top Release Gate & Active Sealed Epoch Summary Card */}
      <section class="ap-card" style={{ padding: "18px 22px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "12px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <strong style={{ fontSize: "16px", color: "#1D1D1F" }}>
                5B-Release · StaticCartridgeLinker (C1..C8) &amp; 5-Leaf Merkle Epoch Seal
              </strong>
              <GlossarySup term="STATIC_LINKER_C1_C8" />
              <GlossarySup term="FIVE_LEAF_EPOCH_SEAL" />
              <span
                data-testid="epoch-promotion-ready-pill"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "5px",
                  padding: "3px 10px",
                  borderRadius: "999px",
                  fontSize: "11px",
                  fontWeight: 600,
                  background: overview?.promotion_ready ? "#E8F8EE" : "#FEF3C7",
                  color: overview?.promotion_ready ? "#15803D" : "#B45309",
                }}
              >
                {overview?.promotion_ready ? <CheckCircleIcon size={12} /> : <AlertIcon size={12} />}
                <span>
                  {overview?.promotion_ready
                    ? `Ready to Seal (${overview.suggested_epoch_code})`
                    : `${(overview?.promotion_blockers ?? []).length} Gate Blocker(s)`}
                </span>
              </span>
            </div>

            <div style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "6px", lineHeight: 1.48 }}>
              Active Sealed Cartridge:{" "}
              <code data-testid="release-active-epoch-code" style={{ fontFamily: "var(--ap-mono)", fontWeight: 600, color: "#1D1D1F" }}>
                {overview?.active_epoch ? overview.active_epoch.epoch_code : "None yet (Wave-1 Cold-Start Draft)"}
              </code>{" "}
              · Promoted families: <strong>{linker?.promoted_family_count ?? 0}</strong> · Held for Screen-2 manual review:{" "}
              <strong>{linker?.quarantined_hold_family_count ?? 0}</strong> · Verified DRG states:{" "}
              <strong style={{ color: "#15803D" }}>{linker?.total_drg_verified_states ?? 0}</strong>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="verify-candidate-build-btn"
              disabled={loading || busyAction !== null}
              onClick={() => void runGuarded("verify", onVerifyCandidateBuild)}
            >
              <RefreshIcon size={13} />
              <span>
                {busyAction === "verify" || loading
                  ? "Verifying C1..C8…"
                  : "Verify Candidate Build (< 3 s · ₹0)"}
              </span>
            </button>
          </div>
        </div>

        {/* 1-Click Graphic-Only Brochure Quarantine Callout when unparsed graphic ordering charts block C4/C6 */}
        {quarantinable.length > 0 && (
          <div
            data-testid="quarantine-graphic-holds-callout"
            style={{
              marginTop: "14px",
              padding: "12px 14px",
              borderRadius: "10px",
              background: "#FFFDF5",
              border: "1px solid #FDE68A",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "10px",
              fontSize: "12px",
              color: "#92400E",
            }}
          >
            <div>
              <strong>Graphic-Only Ordering Charts Detected ({quarantinable.join(", ")}):</strong>{" "}
              These brochures contain vector/diagram-only model codes awaiting Milestone M4 Vision AI (#15). Quarantine them to{" "}
              <code>COMPILED_QUARANTINED_MANUAL_HOLD</code> (Screen-2 Engineer Hold) so verified families can seal cleanly into Epoch E0 without guessing.
            </div>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              data-testid="quarantine-graphic-holds-btn"
              disabled={!canStewardSeal || busyAction !== null}
              onClick={() => void runGuarded("quarantine", onQuarantineGraphicHolds)}
            >
              <span>
                {busyAction === "quarantine"
                  ? "Quarantining…"
                  : `Quarantine ${quarantinable.length} Graphic Brochure(s) to Manual Hold`}
              </span>
            </button>
          </div>
        )}

        {/* Open Catalog / Grammar Conflicts (`t_grammar` Steward Resolution Callout) */}
        {openStewardConflicts.length > 0 && (
          <div
            data-testid="open-steward-conflicts-callout"
            style={{
              marginTop: "12px",
              padding: "12px 14px",
              borderRadius: "10px",
              background: "#FEF2F2",
              border: "1px solid #FCA5A5",
              display: "flex",
              flexDirection: "column",
              gap: "8px",
              fontSize: "12px",
              color: "#991B1B",
            }}
          >
            <div>
              <strong>Open Catalog / Grammar Conflicts ({openStewardConflicts.length}):</strong>{" "}
              Same-tier brochures disagree on ordering-slot structure. Catalog Steward must pin the governing primary grammar signature before sealing.
            </div>
            {openStewardConflicts.map((tk) => (
              <div
                key={tk.ticket_id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "8px",
                  padding: "8px 10px",
                  borderRadius: "8px",
                  background: "#FFFFFF",
                  border: "1px solid #FECACA",
                }}
              >
                <span style={{ color: "#1D1D1F" }}>
                  <strong>
                    {tk.family_code}:{tk.variant_partition_key}
                  </strong>{" "}
                  · <code>{tk.authority_domain}</code> · <code>{tk.conflict_code}</code> ({tk.field_key})
                </span>
                <button
                  type="button"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  data-testid={`resolve-grammar-conflict-btn-${tk.ticket_id}`}
                  disabled={!canStewardSeal || busyAction !== null}
                  onClick={() =>
                    void runGuarded(`resolve-${tk.ticket_id}`, () => onResolveGrammarConflict(tk.ticket_id))
                  }
                >
                  <span>
                    {busyAction === `resolve-${tk.ticket_id}`
                      ? "Pinning Grammar…"
                      : "Pin Governing Primary Grammar (WORM)"}
                  </span>
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Checks C1..C8 Verification Grid */}
      <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="linker-checks-c1-c8-grid">
        <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "10px" }}>
          StaticCartridgeLinker Verification Receipt (Checks C1..C8 + Gate G2)
        </strong>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))",
            gap: "10px",
          }}
        >
          {(linker?.checks ?? []).map((chk) => (
            <div
              key={chk.check_code}
              data-testid={`linker-check-card-${chk.check_code}`}
              style={{
                padding: "11px 13px",
                borderRadius: "10px",
                border: `1px solid ${chk.passed ? "#BBF7D0" : "#FCA5A5"}`,
                background: chk.passed ? "#F8FDF9" : "#FEF2F2",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
                <strong style={{ fontSize: "12.5px", color: "#1D1D1F" }}>
                  {chk.check_code} · {chk.title}
                </strong>
                <span
                  style={{
                    fontSize: "10.5px",
                    fontWeight: 700,
                    padding: "2px 7px",
                    borderRadius: "999px",
                    background: chk.passed ? "#DCFCE7" : "#FEE2E2",
                    color: chk.passed ? "#15803D" : "#B91C1C",
                  }}
                >
                  {chk.passed ? "PASS" : "BLOCKED"}
                </span>
              </div>
              <div style={{ fontSize: "11.5px", color: "#424245", marginTop: "5px", lineHeight: 1.42 }}>
                {chk.summary}
              </div>
              {(chk.diagnostics ?? []).length > 0 && (
                <ul style={{ margin: "6px 0 0 16px", padding: 0, fontSize: "11px", color: "#B91C1C" }}>
                  {(chk.diagnostics ?? []).slice(0, 4).map((d, idx) => (
                    <li key={idx}>{d}</li>
                  ))}
                </ul>
              )}
              {!chk.passed && onJumpToStage && (() => {
                const target = jumpStageForCheck(chk.check_code);
                return (
                  <div style={{ marginTop: "8px" }}>
                    <button
                      type="button"
                      class="ap-btn ap-btn-secondary ap-btn-sm"
                      data-testid={`jump-failing-check-${chk.check_code}`}
                      onClick={() => onJumpToStage(target.stage)}
                    >
                      {target.label}
                    </button>
                  </div>
                );
              })()}
            </div>
          ))}
        </div>
      </section>

      {crucibleContent}

      {/* 5-Leaf Merkle Digests + Co-Sign & Seal Action Card */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))",
          gap: "16px",
          alignItems: "start",
        }}
      >
        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="five-leaf-merkle-card">
          <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
            Canonical 5-Leaf SHA-256 Merkle Seal Digests
          </strong>
          {digests ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "7px", fontSize: "11.5px" }}>
              <div style={{ padding: "8px 10px", borderRadius: "8px", background: "#EBF5FF", color: "#0071E3" }}>
                <strong>Merkle Root:</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)", wordBreak: "break-all" }}>
                  {digests.merkle_root_sha256}
                </code>
              </div>
              <div>
                <strong>Leaf C1 (Ontology, Morphology &amp; OEM):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {(digests.leaf_c1_ontology_and_lexical_sha256 ?? "").slice(0, 24)}…
                </code>
              </div>
              <div>
                <strong>Leaf C2 (Physics, Corrosion, Bore &amp; Certs):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {(digests.leaf_c2_physics_and_standards_sha256 ?? "").slice(0, 24)}…
                </code>
              </div>
              <div>
                <strong>Leaf C3 (Verified DRG &amp; Fluid Humility):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {(digests.leaf_c3_verified_drg_and_gates_sha256 ?? "").slice(0, 24)}…
                </code>
              </div>
              <div>
                <strong>Leaf C4 (Preferences, v2 Hooks &amp; Stationery Pack):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {(digests.leaf_c4_preferences_hooks_templates_sha256 ?? "").slice(0, 24)}…
                </code>
              </div>
              <div>
                <strong>Leaf C5 (CS-1 Cohort &amp; WORM Provenance):</strong>{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>
                  {(digests.leaf_c5_provenance_worm_crucible_sha256 ?? "").slice(0, 24)}…
                </code>
              </div>
              <div style={{ marginTop: "4px", color: "#6E6E73" }}>
                Next Canary Mode:{" "}
                <code style={{ fontFamily: "var(--ap-mono)" }}>{linker?.recommended_canary_mode}</code>
              </div>
            </div>
          ) : (
            <div style={{ fontSize: "12px", color: "#6E6E73" }}>Loading candidate Merkle digests…</div>
          )}
        </section>

        <section class="ap-card" style={{ padding: "16px 20px" }}>
          <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
            Step 4.2 &amp; 4.3 · Peer Safety Sign-Off &amp; Immutable Epoch Seal
          </strong>

          {overview && (overview.promotion_blockers ?? []).length > 0 && (
            <div
              data-testid="epoch-promotion-blockers-box"
              style={{
                marginBottom: "10px",
                padding: "9px 12px",
                borderRadius: "8px",
                background: "#FEF2F2",
                border: "1px solid #FCA5A5",
                color: "#B91C1C",
                fontSize: "12px",
              }}
            >
              <strong>Promotion Gate Blocked:</strong> {(overview.promotion_blockers ?? []).join(" · ")}
            </div>
          )}

          {linker?.safety_cosign_required && (
            <div
              style={{
                marginBottom: "10px",
                padding: "9px 12px",
                borderRadius: "8px",
                background: "#F5F5F7",
                fontSize: "12px",
                color: "#424245",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "8px",
                flexWrap: "wrap",
              }}
            >
              <span>
                <LockIcon size={12} />{" "}
                {overview?.safety_cosign_recorded
                  ? `SAFETY_APPROVER co-signed by ${overview.safety_cosign_recorded.actor_display} (WORM #${overview.safety_cosign_recorded.worm_event_id.slice(0, 8)})`
                  : canSafetyCosign
                    ? "Your active lens includes SAFETY_APPROVER authority (or record explicit Safety Co-Sign first)."
                    : "Requires SAFETY_APPROVER role co-signature before Steward can seal."}
              </span>
              {canSafetyCosign && !overview?.safety_cosign_recorded && (
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  data-testid="cosign-safety-approver-btn"
                  disabled={busyAction !== null}
                  onClick={() =>
                    isStepUpStale && onTriggerStepUpReauth
                      ? onTriggerStepUpReauth()
                      : void runGuarded("cosign", onCosignSafetyApprover)
                  }
                >
                  <span>
                    {busyAction === "cosign"
                      ? "Signing…"
                      : isStepUpStale
                        ? "Sign In & Record Safety Co-Sign"
                        : "Record Safety Co-Sign"}
                  </span>
                </button>
              )}
            </div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: "8px", marginBottom: "12px" }}>
            <label style={{ fontSize: "11.5px", color: "#424245" }}>
              Epoch Identifier (leave blank for canonical <code>{overview?.suggested_epoch_code ?? "EPOCH-E0"}</code>)
              <input
                type="text"
                class="ap-input"
                placeholder={overview?.suggested_epoch_code ?? "EPOCH-CATALOG-E0-..."}
                value={epochCodeDraft}
                onInput={(e) => setEpochCodeDraft((e.target as HTMLInputElement).value)}
                style={{ marginTop: "4px", fontFamily: "var(--ap-mono)", fontSize: "12px" }}
              />
            </label>
            <label style={{ fontSize: "11.5px", color: "#424245" }}>
              WORM Audit Rationale
              <input
                type="text"
                class="ap-input"
                value={rationaleDraft}
                onInput={(e) => setRationaleDraft((e.target as HTMLInputElement).value)}
                style={{ marginTop: "4px", fontSize: "12px" }}
              />
            </label>
          </div>

          {recallPreviewPending && (
            <div
              role="status"
              data-testid="recall-preview-pending-note"
              style={{ fontSize: "12px", color: "#6E6E73", display: "flex", gap: "8px", alignItems: "center" }}
            >
              <span>
                Loading the recall preview for the active epoch. Sealing is available once it has loaded.
              </span>
              {onRefreshRecallBlastRadius && (
                <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => onRefreshRecallBlastRadius()}>
                  Retry
                </button>
              )}
            </div>
          )}
          {hasActiveEpoch && recallBlastRadiusReport && onRecallAcknowledgementChange && (
            <PreSealRecallBlastRadiusBanner
              report={recallBlastRadiusReport}
              acknowledged={recallAcknowledged}
              onAcknowledgementChange={onRecallAcknowledgementChange}
              onRefreshPreview={onRefreshRecallBlastRadius}
            />
          )}

          <button
            type="button"
            class="ap-btn ap-btn-primary"
            data-testid="seal-baseline-epoch-btn"
            disabled={
              !canStewardSeal ||
              !overview?.promotion_ready ||
              busyAction !== null ||
              recallPreviewPending ||
              Boolean(
                hasActiveEpoch &&
                  recallBlastRadiusReport &&
                  (recallBlastRadiusReport.impacted_family_count > 0 ||
                    recallBlastRadiusReport.impacted_open_quotes_count > 0) &&
                  !recallAcknowledged
              )
            }
            onClick={() =>
              void runGuarded("seal", () =>
                onSealBaselineEpoch({
                  epochCode: epochCodeDraft.trim() || null,
                  rationale: rationaleDraft.trim(),
                })
              )
            }
          >
            <LockIcon size={13} />
            <span>
              {busyAction === "seal"
                ? "Sealing Immutable 5-Leaf Epoch & Forking CoW Draft…"
                : `Seal Baseline Epoch (${epochCodeDraft.trim() || overview?.suggested_epoch_code || "Epoch E0"})`}
            </span>
          </button>

          {lastSealReceipt && (
            <div
              data-testid="epoch-seal-receipt-banner"
              style={{
                marginTop: "12px",
                padding: "11px 13px",
                borderRadius: "10px",
                background: "#E8F8EE",
                border: "1px solid #BBF7D0",
                color: "#15803D",
                fontSize: "12px",
                lineHeight: 1.45,
              }}
            >
              <strong>Epoch Sealed &amp; Notarized:</strong>{" "}
              <code style={{ fontFamily: "var(--ap-mono)", fontWeight: 700 }}>{lastSealReceipt.epoch_code}</code> ·{" "}
              {lastSealReceipt.promoted_family_count} promoted families · {lastSealReceipt.drg_verified_states} verified DRG states ·{" "}
              {lastSealReceipt.regime6_synonym_count} synonyms &amp; {lastSealReceipt.regime6_retrieval_chunk_count} retrieval cards projected ·{" "}
              Ed25519 WORM <code>#{(lastSealReceipt.worm_event_id ?? "").slice(0, 8)}</code> · Next CoW Draft{" "}
              <code>#{(lastSealReceipt.next_cow_build_id ?? "").slice(0, 8)}</code>.
            </div>
          )}
        </section>
      </div>

      {/* Post-E0 Only (`Epoch E1+`): Airlocked Blind-Holdout Canary, Causal 3-Bucket & Selective Family Holdback */}
      {hasActiveEpoch && (
        <>
          {canaryCausalContent}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))",
              gap: "16px",
              alignItems: "start",
            }}
          >
            <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="airlocked-canary-gate-card">
              <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
                Airlocked Blind-Holdout Canary Gate (DEV_55 Diffs + Masked Scalar BLIND_HOLDOUT_30 &ge; 0.00%)
              </strong>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "10px" }}>
                {onRunAirlockedCanary && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    data-testid="run-canary-b1-btn"
                    disabled={!canStewardSeal || busyAction !== null}
                    onClick={() => void runGuarded("canary-b1", () => onRunAirlockedCanary("MODE_B1_SYMBOLIC_ONLY_ZERO_LLM"))}
                  >
                    <span>{busyAction === "canary-b1" ? "Evaluating Canary…" : "Run Mode B1 Canary (< 1 s · ₹0)"}</span>
                  </button>
                )}
                {onPromoteCanaryEpoch && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    data-testid="promote-canary-epoch-e1-btn"
                    disabled={
                      !canStewardSeal ||
                      !overview?.promotion_ready ||
                      (canaryReceipt !== null && !canaryReceipt.gate_passed) ||
                      busyAction !== null
                    }
                    onClick={() =>
                      void runGuarded("promote-e1", () =>
                        onPromoteCanaryEpoch({
                          epochCode: epochCodeDraft.trim() || null,
                          rationale: rationaleDraft.trim(),
                        })
                      )
                    }
                  >
                    <LockIcon size={12} />
                    <span>{busyAction === "promote-e1" ? "Promoting Epoch E1…" : "Promote Canary-Verified Epoch E1"}</span>
                  </button>
                )}
              </div>

              {canaryReceipt ? (
                <div style={{ fontSize: "12px", color: "#424245", lineHeight: 1.5 }}>
                  <div>
                    <strong>Gate Verdict:</strong>{" "}
                    <span style={{ fontWeight: 700, color: canaryReceipt.gate_passed ? "#15803D" : "#B91C1C" }}>
                      {canaryReceipt.gate_passed ? "PASS" : "BLOCKED"}
                    </span>{" "}
                    · Mode: <code>{canaryReceipt.canary_mode}</code> ({canaryReceipt.duration_ms} ms)
                  </div>
                  <div>
                    <strong>DEV_55 ({canaryReceipt.dev55_case_count} cases):</strong>{" "}
                    {(canaryReceipt.dev55_baseline_score_bps / 100).toFixed(2)}% &rarr;{" "}
                    {(canaryReceipt.dev55_candidate_score_bps / 100).toFixed(2)}% ·{" "}
                    <strong>Masked BLIND_HOLDOUT_30 ({canaryReceipt.holdout30_case_count} cases):</strong>{" "}
                    <code>{canaryReceipt.masked_holdout_delta_pct_str}</code> (0 item codes exposed) · Safety Violations:{" "}
                    <strong>{canaryReceipt.candidate_safety_violations}</strong>
                    {canaryReceipt.worm_governance_event_id ? (
                      <span>
                        {" "}
                        · WORM Verifier Pin: <code>{canaryReceipt.worm_governance_event_id.slice(0, 8)}</code>
                      </span>
                    ) : null}
                  </div>
                </div>
              ) : (
                <div style={{ fontSize: "12px", color: "#6E6E73" }}>
                  Run Mode B1 Canary to verify 55 DEV_55 cases + masked scalar 30-case blind holdout before Epoch E1 promotion.
                </div>
              )}
            </section>

            {onToggleFamilyHoldback && (
              <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="day2-family-holdback-card">
                <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
                  Selective Family Holdback to Prior Epoch (&Theta;_k)
                </strong>
                <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                  <input
                    type="text"
                    class="ap-input"
                    placeholder="Family code"
                    value={holdbackFamilyDraft}
                    onInput={(e) => setHoldbackFamilyDraft((e.target as HTMLInputElement).value)}
                    style={{ width: "130px", fontFamily: "var(--ap-mono)", fontSize: "12px" }}
                  />
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={!canStewardSeal || busyAction !== null || !holdbackFamilyDraft.trim()}
                    onClick={() =>
                      void runGuarded("holdback", () =>
                        onToggleFamilyHoldback({ familyCode: holdbackFamilyDraft.trim(), holdBack: true })
                      )
                    }
                  >
                    <span>Hold Back Family to &Theta;_k</span>
                  </button>
                </div>
              </section>
            )}
          </div>
        </>
      )}
    </div>
  );
}

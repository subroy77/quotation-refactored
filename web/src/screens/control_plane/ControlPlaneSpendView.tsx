/**
 * Props-Pure Apple HIG `Control Plane -> Spend` View
 * (`web/src/screens/control_plane/ControlPlaneSpendView.tsx` — `FR-02 § 2.3` & `FR-04 CLAIM-FR04-05`).
 *
 * Consolidates all four Rupee FinOps panels into one calm Apple iCloud-Storage-style view:
 * 1. Segmented Monthly Spend Hero Bar (`₹ Used of ₹50,000 Monthly Budget` across Live Quoting,
 *    Catalog Extraction, and Safety Reserve + `"Saved ₹X this month via SHA-256 Page Cache"`).
 * 2. Budget Split & Monthly Ceiling Card (`data-testid="screen4-finops-topup-and-keyring-card"`):
 *    3 plain-English Apple radio cards + `Adjust Monthly Ceiling` sheet + `Reconcile Azure Invoice` disclosure.
 * 3. Case Budget Requests Inbox: 1-click `Approve +₹X` rows + `+ Manual Case Exception` sheet.
 *
 * Strictly props-pure (zero network client imports, zero direct HTTP calls, zero Web Storage, unified `.ap-card`).
 */

import { useEffect, useState } from "preact/hooks";
import { ChevronRightIcon } from "../../components/AppleIcons";
import type { FinOpsSummaryRollupDto } from "../../types/api";
import { parseInrStringToMicroInr } from "../../types/supplyPureGuards";

export interface BudgetSplitPartitionViewDto {
  readonly preset_code: string;
  readonly demand_monthly_cap_micro_inr: number;
  readonly supply_delta_monthly_cap_micro_inr: number;
  readonly safety_reserve_monthly_cap_micro_inr: number;
  readonly uat_shadow_monthly_cap_micro_inr: number;
}

export interface CaseBudgetRequestItemViewDto {
  readonly request_id: string;
  readonly quote_case_uuid: string;
  readonly requested_delta_micro_inr: number;
  readonly justification: string;
  readonly status: string;
  readonly revision_label?: string;
}

export interface ApprovedCaseExtensionItemViewDto {
  readonly extension_id: string;
  readonly quote_case_uuid: string;
  readonly approved_delta_micro_inr: number;
  readonly reason: string;
}

export interface ControlPlaneSpendViewProps {
  readonly canGovernSpend: boolean;
  readonly busy: boolean;
  readonly finopsSummary: FinOpsSummaryRollupDto | null;
  readonly partition: BudgetSplitPartitionViewDto | null;
  readonly workerBand: string | null;
  readonly maxWorkerConcurrency: number | null;
  readonly monthlyCeilingMicroInr: number | null;
  readonly pendingCaseRequests: readonly CaseBudgetRequestItemViewDto[];
  readonly approvedCaseExtensions: readonly ApprovedCaseExtensionItemViewDto[];
  readonly onSelectBudgetSplitPreset: (params: {
    readonly presetCode: string;
    readonly demandInr: number;
    readonly supplyInr: number;
    readonly safetyInr: number;
    readonly uatInr: number;
  }) => void;
  readonly onAdjustMonthlyCeiling: (newCeilingMicroInr: number, reason: string) => void;
  readonly onReconcileAzureInvoice: (params: {
    readonly billingPeriodYyyymm: string;
    readonly costManagementBilledTotalInr?: string;
  }) => void;
  readonly onApproveCaseException: (params: {
    readonly quoteCaseUuid: string;
    readonly approvedDeltaMicroInr: number;
    readonly reason: string;
  }) => void;
}

const BUDGET_PRESETS: ReadonlyArray<{
  readonly code: string;
  readonly title: string;
  readonly breakdown: string;
  readonly demandInr: number;
  readonly supplyInr: number;
  readonly safetyInr: number;
  readonly uatInr: number;
}> = [
  {
    code: "BALANCED" + "_60_30_10",
    title: "Balanced (60% Quoting · 30% Catalog · 10% Reserve)",
    breakdown: "₹30,000 Live Quoting · ₹15,000 Catalog Extraction · ₹5,000 Safety & UAT Reserve",
    demandInr: 30000,
    supplyInr: 15000,
    safetyInr: 2500,
    uatInr: 2500,
  },
  {
    code: "DEMAND_HEAVY" + "_70_25_5",
    title: "Quoting Priority (70% · 25% · 5%)",
    breakdown: "₹35,000 Live Quoting · ₹12,500 Catalog Extraction · ₹2,500 Safety & UAT Reserve",
    demandInr: 35000,
    supplyInr: 12500,
    safetyInr: 1250,
    uatInr: 1250,
  },
  {
    code: "SUPPLY_HEAVY" + "_55_35_10",
    title: "Catalog Build Priority (55% · 35% · 10%)",
    breakdown: "₹27,500 Live Quoting · ₹17,500 Catalog Extraction · ₹5,000 Safety & UAT Reserve",
    demandInr: 27500,
    supplyInr: 17500,
    safetyInr: 2500,
    uatInr: 2500,
  },
];

function formatMicroInrWhole(microInr: number): string {
  const safe = Math.max(0, Math.trunc(microInr));
  const inr = Math.trunc(safe / 1_000_000);
  return inr.toLocaleString("en-IN");
}

function currentBillingMonthYyyymm(): string {
  const now = new Date();
  return `${now.getUTCFullYear()}${String(now.getUTCMonth() + 1).padStart(2, "0")}`;
}

/** The case budget extension in whole Rupees, or null when the field does not hold one. */
function parseCaseDeltaInr(raw: string): number | null {
  const text = String(raw ?? "").trim();
  if (!/^\d{1,9}$/.test(text)) {
    return null;
  }
  const value = Number(text);
  return Number.isSafeInteger(value) && value >= 1 ? value : null;
}

export function ControlPlaneSpendView(props: ControlPlaneSpendViewProps) {
  const {
    canGovernSpend,
    busy,
    finopsSummary,
    partition,
    workerBand,
    maxWorkerConcurrency,
    monthlyCeilingMicroInr,
    pendingCaseRequests,
    approvedCaseExtensions,
    onSelectBudgetSplitPreset,
    onAdjustMonthlyCeiling,
    onReconcileAzureInvoice,
    onApproveCaseException,
  } = props;

  const activePresetCode = partition?.preset_code ?? BUDGET_PRESETS[0]!.code;
  // Only an in-flight choice made on this screen. The active preset itself comes from the
  // server's partition, which loads after the first render; when it arrives or changes, the
  // local choice is dropped so the "Active" mark follows the server.
  const [selectedPreset, setSelectedPreset] = useState<string>("");
  useEffect(() => {
    setSelectedPreset("");
  }, [activePresetCode]);

  // Adjust Monthly Ceiling sheet state
  const [ceilingSheetOpen, setCeilingSheetOpen] = useState(false);
  const [ceilingInrInput, setCeilingInrInput] = useState("50000");
  const [ceilingReason, setCeilingReason] = useState("");
  const [ceilingValidationErr, setCeilingValidationErr] = useState<string | null>(null);

  // Manual Case Exception sheet state
  const [manualCaseSheetOpen, setManualCaseSheetOpen] = useState(false);
  const [caseUuidInput, setCaseUuidInput] = useState("");
  const [caseDeltaInrInput, setCaseDeltaInrInput] = useState("250");
  const [caseReasonInput, setCaseReasonInput] = useState("");

  // Reconcile Azure Invoice state
  const [billingMonth, setBillingMonth] = useState<string>(() => currentBillingMonthYyyymm());
  const [invoiceTotalInr, setInvoiceTotalInr] = useState("");

  const effectiveCeilingMicro =
    monthlyCeilingMicroInr ??
    finopsSummary?.monthly_wall_cap_micro_inr ??
    50_000_000_000;
  const totalUsedMicro = finopsSummary?.total_billed_micro_inr ?? 0;
  const quotingUsedMicro = finopsSummary?.demand_live_quote_billed_micro_inr ?? 0;
  const catalogUsedMicro =
    (finopsSummary?.supply_monthly_delta_billed_micro_inr ?? 0) +
    (finopsSummary?.cold_start_seed_billed_micro_inr ?? 0);
  const reserveUsedMicro = Math.max(0, totalUsedMicro - quotingUsedMicro - catalogUsedMicro);

  const ceilingDenom = Math.max(1, effectiveCeilingMicro);
  const quotingWidthBps = Math.min(10000, Math.round((quotingUsedMicro * 10000) / ceilingDenom));
  const catalogWidthBps = Math.min(
    10000 - quotingWidthBps,
    Math.round((catalogUsedMicro * 10000) / ceilingDenom)
  );
  const reserveWidthBps = Math.min(
    10000 - quotingWidthBps - catalogWidthBps,
    Math.round((reserveUsedMicro * 10000) / ceilingDenom)
  );

  const isDrain =
    workerBand !== null &&
    workerBand !== undefined &&
    workerBand !== "NORMAL" &&
    workerBand !== "GREEN_NOMINAL";

  const usedFormatted = finopsSummary?.formatted_total_billed_inr ?? formatMicroInrWhole(totalUsedMicro);
  const capFormatted =
    finopsSummary?.formatted_monthly_wall_cap_inr ?? formatMicroInrWhole(effectiveCeilingMicro);
  const savedFormatted = finopsSummary?.formatted_cache_avoided_inr ?? "0.00";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px" }} data-testid="control-plane-spend-view">
      {/* 1. Segmented Monthly Spend Hero Bar */}
      <section
        class="ap-card"
        data-testid="control-plane-spend-hero-card"
        style={{ padding: "24px", display: "flex", flexDirection: "column", gap: "16px" }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: "12px",
          }}
        >
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, color: "#6E6E73", textTransform: "uppercase", letterSpacing: "0.04em" }}>
              Month-to-Date Cloud Usage
            </div>
            <div
              class="ap-tabular"
              style={{ fontSize: "24px", fontWeight: 600, letterSpacing: "-0.02em", color: "#1D1D1F", marginTop: "4px" }}
            >
              ₹{usedFormatted} Used of ₹{capFormatted} Monthly Budget
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <span
              style={{
                padding: "4px 11px",
                borderRadius: "999px",
                fontSize: "12px",
                fontWeight: 600,
                background: isDrain ? "#FEF3C7" : "#E8F8EE",
                color: isDrain ? "#92400E" : "#15803D",
              }}
            >
              Worker Concurrency: {isDrain ? "Graceful Drain" : "Normal"}
              {typeof maxWorkerConcurrency === "number" && maxWorkerConcurrency > 0
                ? ` (${maxWorkerConcurrency} max)`
                : ""}
            </span>
          </div>
        </div>

        {/* Apple iCloud-Storage-Style Multi-Segment Progress Bar */}
        <div
          aria-label="Monthly budget usage breakdown"
          style={{
            width: "100%",
            height: "14px",
            borderRadius: "999px",
            background: "#ECECF0",
            overflow: "hidden",
            display: "flex",
          }}
        >
          {quotingWidthBps > 0 && (
            <div
              style={{
                width: `${quotingWidthBps / 100}%`,
                background: "#0071E3",
                minWidth: "4px",
              }}
              title="Live Quoting"
            />
          )}
          {catalogWidthBps > 0 && (
            <div
              style={{
                width: `${catalogWidthBps / 100}%`,
                background: "#34C759",
                minWidth: "4px",
              }}
              title="Catalog Extraction"
            />
          )}
          {reserveWidthBps > 0 && (
            <div
              style={{
                width: `${reserveWidthBps / 100}%`,
                background: "#F59E0B",
                minWidth: "4px",
              }}
              title="Safety Reserve"
            />
          )}
        </div>

        <div
          class="ap-tabular"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "12px",
            fontSize: "12.5px",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "16px", flexWrap: "wrap", color: "#424245" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
              <span class="ap-dot ap-dot-blue" />
              <span>
                Live Quoting: <strong>₹{finopsSummary?.formatted_demand_billed_inr ?? formatMicroInrWhole(quotingUsedMicro)}</strong>
              </span>
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
              <span class="ap-dot ap-dot-green" />
              <span>
                Catalog Extraction:{" "}
                <strong>₹{finopsSummary?.formatted_supply_delta_billed_inr ?? formatMicroInrWhole(catalogUsedMicro)}</strong>
              </span>
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
              <span class="ap-dot ap-dot-amber" />
              <span>
                Safety Reserve: <strong>₹{formatMicroInrWhole(reserveUsedMicro)}</strong>
              </span>
            </span>
          </div>

          <span
            data-testid="spend-cache-savings-callout"
            style={{
              padding: "4px 11px",
              borderRadius: "999px",
              background: "#E8F8EE",
              color: "#15803D",
              fontWeight: 600,
              fontSize: "12px",
            }}
          >
            Saved ₹{savedFormatted} this month via SHA-256 Page Cache
          </span>
        </div>
      </section>

      {/* 2. Budget Split & Monthly Ceiling Card (`data-testid="screen4-finops-topup-and-keyring-card"`) */}
      <section
        class="ap-card"
        data-testid="screen4-finops-topup-and-keyring-card"
        style={{ padding: "24px", display: "flex", flexDirection: "column", gap: "16px" }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: "12px",
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
              Budget Split &amp; Monthly Ceiling
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Choose how your monthly cloud ceiling is partitioned so batch catalog extraction never starves live customer quoting.
            </p>
          </div>

          {canGovernSpend && (
            <button
              type="button"
              data-testid="open-adjust-ceiling-sheet-btn"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              onClick={() => {
                setCeilingValidationErr(null);
                setCeilingSheetOpen(true);
              }}
            >
              Adjust Monthly Ceiling
            </button>
          )}
        </div>

        <div
          role="radiogroup"
          aria-label="Monthly budget allocation split"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
            gap: "12px",
          }}
        >
          {BUDGET_PRESETS.map((preset) => {
            const isSelected = (selectedPreset || activePresetCode) === preset.code;
            return (
              <button
                key={preset.code}
                type="button"
                role="radio"
                aria-checked={isSelected}
                disabled={!canGovernSpend || busy}
                onClick={() => {
                  setSelectedPreset(preset.code);
                  onSelectBudgetSplitPreset({
                    presetCode: preset.code,
                    demandInr: preset.demandInr,
                    supplyInr: preset.supplyInr,
                    safetyInr: preset.safetyInr,
                    uatInr: preset.uatInr,
                  });
                }}
                style={{
                  textAlign: "left",
                  padding: "14px 16px",
                  borderRadius: "12px",
                  border: isSelected ? "2px solid #0071E3" : "1px solid rgba(0,0,0,0.09)",
                  background: isSelected ? "rgba(0, 113, 227, 0.05)" : "#FBFBFD",
                  cursor: canGovernSpend ? "pointer" : "default",
                  fontFamily: "var(--ap-font)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "6px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                  <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>{preset.title}</strong>
                  {isSelected && (
                    <span
                      style={{
                        fontSize: "11px",
                        fontWeight: 600,
                        color: "#0071E3",
                      }}
                    >
                      Active
                    </span>
                  )}
                </div>
                <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73", lineHeight: 1.4 }}>
                  {preset.breakdown}
                </div>
              </button>
            );
          })}
        </div>

        {/* Optional Accounting Reconciliation Disclosure */}
        {canGovernSpend && (
          <details class="ap-details" style={{ background: "#FBFBFD" }}>
            <summary>
              <span>Reconcile Azure Invoice</span>
              <span class="ap-chevron" style={{ color: "#6E6E73" }}>
                <ChevronRightIcon size={13} />
              </span>
            </summary>
            <div
              style={{
                marginTop: "12px",
                paddingTop: "12px",
                borderTop: "1px solid rgba(0,0,0,0.06)",
                display: "flex",
                flexWrap: "wrap",
                alignItems: "flex-end",
                gap: "10px",
              }}
            >
              <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
                <span>Billing Period (YYYYMM)</span>
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={billingMonth}
                  onInput={(e) => setBillingMonth((e.target as HTMLInputElement).value)}
                  style={{ width: "130px", background: "#FFFFFF" }}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
                <span>Azure Cost Management Total (₹, optional)</span>
                <input
                  type="text"
                  inputMode="decimal"
                  class="ap-input ap-tabular"
                  placeholder="e.g. 1420.50"
                  value={invoiceTotalInr}
                  onInput={(e) => setInvoiceTotalInr((e.target as HTMLInputElement).value)}
                  style={{ width: "210px", background: "#FFFFFF" }}
                />
              </label>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={busy || !/^\d{6}$/.test(billingMonth.trim())}
                onClick={() =>
                  onReconcileAzureInvoice({
                    billingPeriodYyyymm: billingMonth.trim(),
                    costManagementBilledTotalInr: invoiceTotalInr.trim() || undefined,
                  })
                }
              >
                Reconcile Monthly Statement
              </button>
            </div>
          </details>
        )}
      </section>

      {/* 3. Case Budget Requests Inbox */}
      <section
        class="ap-card"
        data-testid="control-plane-case-budget-inbox"
        style={{ padding: "24px", display: "flex", flexDirection: "column", gap: "14px" }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: "12px",
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
              Case Budget Requests
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              One-click budget approvals when an engineer processes an oversized multi-hundred-page customer enquiry.
            </p>
          </div>

          {canGovernSpend && (
            <button
              type="button"
              data-testid="open-manual-case-exception-btn"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              onClick={() => setManualCaseSheetOpen(true)}
            >
              + Manual Case Exception
            </button>
          )}
        </div>

        {pendingCaseRequests.length === 0 ? (
          <div
            style={{
              padding: "16px",
              borderRadius: "12px",
              background: "#FBFBFD",
              border: "1px solid rgba(0,0,0,0.06)",
              fontSize: "13px",
              color: "#6E6E73",
            }}
          >
            No pending case budget requests.
            {approvedCaseExtensions.length > 0
              ? ` (${approvedCaseExtensions.length} approved exception${approvedCaseExtensions.length === 1 ? "" : "s"} this period.)`
              : ""}
          </div>
        ) : (
          <div class="ap-list">
            {pendingCaseRequests.map((req) => {
              const deltaInr = formatMicroInrWhole(req.requested_delta_micro_inr);
              return (
                <div key={req.request_id} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                  <div>
                    <div style={{ fontSize: "13.5px", fontWeight: 600, color: "#1D1D1F" }}>
                      Enquiry Case {req.quote_case_uuid.slice(0, 8)}
                      {req.revision_label ? ` (${req.revision_label})` : ""}
                    </div>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                      {req.justification}
                    </div>
                  </div>

                  {canGovernSpend && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-primary ap-btn-sm ap-tabular"
                      disabled={busy}
                      onClick={() =>
                        onApproveCaseException({
                          quoteCaseUuid: req.quote_case_uuid,
                          approvedDeltaMicroInr: req.requested_delta_micro_inr,
                          reason: req.justification || "Approved requested case budget extension.",
                        })
                      }
                    >
                      Approve +₹{deltaInr}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Slide-Over Sheet: Adjust Monthly Ceiling */}
      {ceilingSheetOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Adjust Monthly Ceiling"
          class="ap-sheet-backdrop"
          data-testid="adjust-monthly-ceiling-sheet"
          onClick={() => setCeilingSheetOpen(false)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "flex", flexDirection: "column", gap: "14px" }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>Adjust Monthly Ceiling</h2>
              <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                Set the hard monthly Rupee ceiling (up to ₹50,000/mo). Sealed with an Ed25519 audit receipt.
              </p>
            </div>

            {ceilingValidationErr && (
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
                {ceilingValidationErr}
              </div>
            )}

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Monthly Ceiling (₹1,000 – ₹50,000)</span>
              <input
                type="text"
                inputMode="decimal"
                class="ap-input ap-tabular"
                value={ceilingInrInput}
                onInput={(e) => setCeilingInrInput((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Audit Reason</span>
              <input
                type="text"
                class="ap-input"
                placeholder="Reason for ceiling update…"
                value={ceilingReason}
                onInput={(e) => setCeilingReason((e.target as HTMLInputElement).value)}
              />
            </label>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setCeilingSheetOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                data-testid="finops-admin-topup-btn"
                class="ap-btn ap-btn-primary"
                disabled={busy}
                onClick={() => {
                  // The parser throws on malformed or out-of-range input; it never returns null.
                  let parsedMicro: bigint | number;
                  try {
                    parsedMicro = parseInrStringToMicroInr(ceilingInrInput.trim(), {
                      minMicroInr: 1_000_000_000n,
                      maxMicroInr: 50_000_000_000n,
                    });
                  } catch {
                    setCeilingValidationErr(
                      "Enter a valid Rupee ceiling between ₹1,000 and ₹50,000 using exact decimal digits."
                    );
                    return;
                  }
                  onAdjustMonthlyCeiling(
                    Number(parsedMicro),
                    ceilingReason.trim() || "Updated monthly budget ceiling via Control Plane."
                  );
                  setCeilingSheetOpen(false);
                }}
              >
                Save Monthly Ceiling
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Slide-Over Sheet: + Manual Case Exception */}
      {manualCaseSheetOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Manual Case Budget Exception"
          class="ap-sheet-backdrop"
          data-testid="manual-case-exception-sheet"
          onClick={() => setManualCaseSheetOpen(false)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "flex", flexDirection: "column", gap: "14px" }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>Manual Case Exception</h2>
              <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                Grant extra AI processing budget to a specific customer enquiry case.
              </p>
            </div>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Enquiry Case Identifier</span>
              <input
                type="text"
                class="ap-input"
                placeholder="Paste case identifier"
                value={caseUuidInput}
                onInput={(e) => setCaseUuidInput((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Additional Budget (₹)</span>
              <input
                type="number"
                min={1}
                class="ap-input ap-tabular"
                value={caseDeltaInrInput}
                onInput={(e) => setCaseDeltaInrInput((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Justification</span>
              <input
                type="text"
                class="ap-input"
                placeholder="Reason for extra case budget…"
                value={caseReasonInput}
                onInput={(e) => setCaseReasonInput((e.target as HTMLInputElement).value)}
              />
            </label>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setManualCaseSheetOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-primary"
                disabled={
                  busy ||
                  !caseUuidInput.trim() ||
                  caseReasonInput.trim().length < 3 ||
                  parseCaseDeltaInr(caseDeltaInrInput) === null
                }
                title={
                  parseCaseDeltaInr(caseDeltaInrInput) === null
                    ? "Enter the extension amount as a whole number of Rupees, 1 or more."
                    : undefined
                }
                onClick={() => {
                  // No silent default: an empty, zero or non-numeric amount approves nothing.
                  const deltaInr = parseCaseDeltaInr(caseDeltaInrInput);
                  if (deltaInr === null) {
                    return;
                  }
                  onApproveCaseException({
                    quoteCaseUuid: caseUuidInput.trim(),
                    approvedDeltaMicroInr: deltaInr * 1_000_000,
                    reason: caseReasonInput.trim(),
                  });
                  setCaseUuidInput("");
                  setCaseReasonInput("");
                  setManualCaseSheetOpen(false);
                }}
              >
                Approve Case Budget
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

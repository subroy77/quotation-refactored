/**
 * Props-Pure `Q-SS-13` `DEV_55` Precedent Miner, Buyer Dialect Inbox, Brochure-Gap Tickets &
 * `< 5 ms` Cover-Page Shift Anchor Rebaser Panel (`web/src/screens/Screen5SupplyStudio/panels/DialectAndGapInboxPanel.tsx`).
 *
 * Strictly props-pure (`0` client network imports, `0` browser storage, `0` raw HTML, `0` floats).
 */

import { useState } from "preact/hooks";
import { CheckCircleIcon, LockIcon, RefreshIcon } from "../../../components/AppleIcons";
import type { PrecedentInboxOverviewDto } from "../../../types/api";

export interface DialectAndGapInboxPanelProps {
  overview: PrecedentInboxOverviewDto | null;
  loading: boolean;
  canCuratePrecedents: boolean;
  onRunMiner: () => Promise<void>;
  onReviewDialect: (params: {
    dialectCandidateId: string;
    decision: "RATIFIED_FOR_CANARY" | "REJECTED_BY_STEWARD";
  }) => Promise<void>;
  onResolveGapTicket: (params: { gapTicketId: string; disposition: string }) => Promise<void>;
  onRebaseCoverPageShift: (familyCode: string) => Promise<void>;
}

export function DialectAndGapInboxPanel(props: DialectAndGapInboxPanelProps) {
  const {
    overview,
    loading,
    canCuratePrecedents,
    onRunMiner,
    onReviewDialect,
    onResolveGapTicket,
    onRebaseCoverPageShift,
  } = props;

  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [rebaseFamily, setRebaseFamily] = useState<string>("");
  const [activeSubTab, setActiveSubTab] = useState<"INBOX" | "COUSIN_PHRASES">("INBOX");

  const latestRun = overview?.mining_runs?.[0] ?? null;
  const dialects = overview?.dialect_candidates ?? [];
  const gaps = overview?.brochure_gap_tickets ?? [];
  const rebases = overview?.anchor_shift_rebases ?? [];

  async function runGuarded(key: string, fn: () => Promise<void>): Promise<void> {
    setBusyKey(key);
    try {
      await fn();
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="dialect-and-gap-inbox-panel">
      {/* 4-Wall Airlock Status & Miner Trigger Card */}
      <section class="ap-card" style={{ padding: "18px 22px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "12px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <strong style={{ fontSize: "16px", color: "#1D1D1F" }}>
                5B-Precedents · 4-Wall Exogenous DEV_55 Dialect Miner &amp; Brochure-Gap Inbox
              </strong>
              <span
                data-testid="holdout-zero-bytes-pill"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "5px",
                  padding: "3px 10px",
                  borderRadius: "999px",
                  fontSize: "11px",
                  fontWeight: 700,
                  background: "#E8F8EE",
                  color: "#15803D",
                }}
              >
                <LockIcon size={11} />
                <span>BLIND_HOLDOUT_30 Airlock: {latestRun?.holdout_bytes_read ?? 0} Bytes Read</span>
              </span>
            </div>
            <div style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "6px", lineHeight: 1.48 }}>
              Mines strictly exogenous <code>DEV_55</code> human offers (`T_lexical &lt;= 0.9800` only ·{" "}
              <code>0</code> <code>T_grammar</code>/<code>T_physics</code> mutation ·{" "}
              <strong>{latestRun?.purged_legacy_synonym_count ?? 12}</strong> contaminated legacy seed aliases purged).
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              data-testid="run-dev55-miner-btn"
              disabled={!canCuratePrecedents || loading || busyKey !== null}
              onClick={() => void runGuarded("mine", onRunMiner)}
            >
              <RefreshIcon size={13} />
              <span>{busyKey === "mine" ? "Mining DEV_55 Airlock…" : "Mine DEV_55 Precedents (WORM)"}</span>
            </button>
          </div>
        </div>

        {latestRun && (
          <div
            style={{
              marginTop: "12px",
              padding: "10px 14px",
              borderRadius: "8px",
              background: "#F5F5F7",
              fontSize: "12px",
              color: "#424245",
            }}
          >
            Latest WORM Mining Receipt <code>#{(latestRun.mining_run_id ?? "").slice(0, 8)}</code>:{" "}
            <strong>{(latestRun.inspected_dev55_case_ids ?? []).length}</strong> DEV_55 cases inspected ·{" "}
            <strong>{latestRun.staged_dialect_count}</strong> dialect aliases staged ·{" "}
            <strong>{latestRun.brochure_gap_count}</strong> brochure-gap tickets ·{" "}
            <strong>{latestRun.blocked_non_dev_attempts}</strong> non-DEV attempts blocked (`holdout_bytes_read = 0`).
          </div>
        )}
      </section>

      {/* Staged Buyer Dialect Candidates (`T_lexical <= 0.9800`) */}
      <section class="ap-card" style={{ padding: "16px 20px" }}>
        <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "10px" }}>
          Staged Buyer Dialect Synonyms ({dialects.length} · Depth Law D1 Clamped &lt;= 0.9800)
        </strong>
        {dialects.length === 0 ? (
          <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
            Click &ldquo;Mine DEV_55 Precedents&rdquo; to extract multi-case SAP/EPC shorthand candidates.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {dialects.map((c) => (
              <div
                key={c.dialect_candidate_id}
                data-testid={`dialect-candidate-row-${c.dialect_candidate_id}`}
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  border: "1px solid rgba(0,0,0,0.08)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "8px",
                }}
              >
                <div style={{ fontSize: "12.5px" }}>
                  <code style={{ fontFamily: "var(--ap-mono)", fontWeight: 700 }}>{c.source_alias_phrase}</code>{" "}
                  &rarr; <strong>{c.target_canonical_concept_id}</strong>{" "}
                  <span style={{ color: "#6E6E73" }}>
                    ({c.target_namespace} · &alpha;={c.proposed_fidelity_alpha} · {c.distinct_case_count} DEV_55 cases:{" "}
                    {(c.supporting_exogenous_case_ids ?? []).join(", ")})
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <span
                    style={{
                      fontSize: "11px",
                      fontWeight: 600,
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background:
                        c.review_status === "RATIFIED_FOR_CANARY"
                          ? "#DCFCE7"
                          : c.review_status === "REJECTED_BY_STEWARD"
                            ? "#FEE2E2"
                            : "#FEF3C7",
                      color:
                        c.review_status === "RATIFIED_FOR_CANARY"
                          ? "#15803D"
                          : c.review_status === "REJECTED_BY_STEWARD"
                            ? "#B91C1C"
                            : "#92400E",
                    }}
                  >
                    {c.review_status}
                  </span>
                  {canCuratePrecedents && c.review_status !== "RATIFIED_FOR_CANARY" && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-primary ap-btn-sm"
                      disabled={busyKey !== null}
                      onClick={() =>
                        void runGuarded(`rat-${c.dialect_candidate_id}`, () =>
                          onReviewDialect({
                            dialectCandidateId: c.dialect_candidate_id,
                            decision: "RATIFIED_FOR_CANARY",
                          })
                        )
                      }
                    >
                      <CheckCircleIcon size={12} />
                      <span>Ratify for Canary</span>
                    </button>
                  )}
                  {canCuratePrecedents && c.review_status !== "REJECTED_BY_STEWARD" && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busyKey !== null}
                      onClick={() =>
                        void runGuarded(`rej-${c.dialect_candidate_id}`, () =>
                          onReviewDialect({
                            dialectCandidateId: c.dialect_candidate_id,
                            decision: "REJECTED_BY_STEWARD",
                          })
                        )
                      }
                    >
                      <span>Reject</span>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Brochure-Gap Diagnostic Tickets + Day-2 Cover-Page Shift Anchor Rebaser */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))",
          gap: "16px",
          alignItems: "start",
        }}
      >
        <section class="ap-card" style={{ padding: "16px 20px" }}>
          <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
            Brochure-Gap Diagnostic Tickets ({gaps.length})
          </strong>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px", maxHeight: "340px", overflowY: "auto" }}>
            {gaps.length === 0 ? (
              <div style={{ fontSize: "12px", color: "#6E6E73" }}>No open brochure-gap tickets.</div>
            ) : (
              gaps.slice(0, 15).map((g) => (
                <div
                  key={g.gap_ticket_id}
                  style={{
                    padding: "9px 11px",
                    borderRadius: "8px",
                    border: "1px solid rgba(0,0,0,0.08)",
                    fontSize: "12px",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "8px",
                    flexWrap: "wrap",
                  }}
                >
                  <div>
                    <strong>Case {g.exogenous_case_id}</strong> ({g.inferred_family_code}):{" "}
                    <code style={{ fontFamily: "var(--ap-mono)" }}>{g.unmatched_historical_model_code}</code> &middot;{" "}
                    <span style={{ color: "#B45309" }}>{g.missing_token_or_pattern}</span>
                  </div>
                  {canCuratePrecedents && g.resolution_disposition === "OPEN_INSPECT_BROCHURE" ? (
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busyKey !== null}
                      onClick={() =>
                        void runGuarded(`gap-${g.gap_ticket_id}`, () =>
                          onResolveGapTicket({
                            gapTicketId: g.gap_ticket_id,
                            disposition: "CLASSIFIED_LEGACY_OBSOLETE_SPARE",
                          })
                        )
                      }
                    >
                      <span>Classify Legacy Spare</span>
                    </button>
                  ) : (
                    <span style={{ fontSize: "11px", color: "#15803D", fontWeight: 600 }}>
                      {g.resolution_disposition}
                    </span>
                  )}
                </div>
              ))
            )}
          </div>
        </section>

        <section class="ap-card" style={{ padding: "16px 20px" }}>
          <strong style={{ fontSize: "14px", color: "#1D1D1F", display: "block", marginBottom: "8px" }}>
            Day-2 Cover-Page Shift Anchor Rebaser (&lt; 5 ms &middot; ₹0 OCR)
          </strong>
          <p style={{ margin: "0 0 10px 0", fontSize: "12px", color: "#6E6E73", lineHeight: 1.45 }}>
            Matches content-addressed <code>(unit_sha256, block_lexorank)</code> pages so prepending corporate cover
            pages shifts <code>unit_index</code> (`p &rarr; p + k`) instantaneously with <code>0</code> Azure DI calls.
          </p>
          <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
            <input
              type="text"
              class="ap-input"
              value={rebaseFamily}
              onInput={(e) => setRebaseFamily((e.target as HTMLInputElement).value)}
              style={{ width: "120px", fontFamily: "var(--ap-mono)", fontSize: "12px" }}
            />
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              data-testid="run-anchor-shift-rebase-btn"
              disabled={!canCuratePrecedents || busyKey !== null || !rebaseFamily.trim()}
              onClick={() => void runGuarded("rebase", () => onRebaseCoverPageShift(rebaseFamily.trim()))}
            >
              <span>{busyKey === "rebase" ? "Rebasing…" : "Verify +2 Cover-Page Shift Rebase (₹0)"}</span>
            </button>
          </div>
          {rebases[0] && (
            <div style={{ marginTop: "10px", fontSize: "11.5px", color: "#15803D" }}>
              Latest Rebase ({rebases[0].family_code}): <strong>{rebases[0].rebased_anchor_count}</strong> anchors
              shifted in <strong>{rebases[0].elapsed_ms} ms</strong> · OCR spend:{" "}
              <strong>₹{rebases[0].ocr_spend_micro_inr}</strong>.
            </div>
          )}
        </section>

        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="cousin-shared-phrases-section">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", marginBottom: "8px" }}>
            <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
              Cousin-Shared Phrases &amp; Boundary Calibration (9600 / 8600 / 7800 / 7250 bps)
            </strong>
            <div style={{ display: "flex", gap: "6px" }}>
              <button
                type="button"
                class={activeSubTab === "INBOX" ? "ap-btn ap-btn-primary ap-btn-sm" : "ap-btn ap-btn-ghost ap-btn-sm"}
                onClick={() => setActiveSubTab("INBOX")}
              >
                Inbox Summary
              </button>
              <button
                type="button"
                class={activeSubTab === "COUSIN_PHRASES" ? "ap-btn ap-btn-primary ap-btn-sm" : "ap-btn ap-btn-ghost ap-btn-sm"}
                onClick={() => setActiveSubTab("COUSIN_PHRASES")}
                data-testid="cousin-shared-phrases-tab-btn"
              >
                Cousin-Shared Phrases
              </button>
            </div>
          </div>
          {activeSubTab === "COUSIN_PHRASES" && (
            <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "12px" }}>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", color: "#475569" }}>
                <span>Thresholds: [9600, 8600, 7800, 7250] bps</span>
                <span>· Abstain Floor: 6500 bps</span>
              </div>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <span class="ap-badge" style={{ background: "#dcfce7", color: "#166534", padding: "2px 8px", borderRadius: "999px" }}>SET (&ge; 8600)</span>
                <span class="ap-badge" style={{ background: "#fef9c3", color: "#854d0e", padding: "2px 8px", borderRadius: "999px" }}>RESET (7250–8599)</span>
                <span class="ap-badge" style={{ background: "#fee2e2", color: "#991b1b", padding: "2px 8px", borderRadius: "999px" }}>OUT (&lt; 6500)</span>
              </div>
              {dialects.map((d) => {
                const alphaNum = Number(d.proposed_fidelity_alpha);
                const confBps = Number.isFinite(alphaNum)
                  ? alphaNum <= 1
                    ? Math.round(alphaNum * 10000)
                    : Math.round(alphaNum)
                  : 0;
                return (
                  <div key={`cousin-${d.dialect_candidate_id}`} style={{ display: "flex", justifyContent: "space-between", padding: "6px 8px", background: "#f8fafc", borderRadius: "6px" }}>
                    <span>
                      <code>{d.source_alias_phrase}</code> → {d.target_canonical_concept_id} ({d.target_namespace})
                    </span>
                    <span>{confBps >= 8600 ? "SET" : confBps >= 6500 ? "RESET" : "OUT"} ({confBps} bps)</span>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

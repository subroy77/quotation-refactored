/**
 * CatalogReTriageControlsPanel.tsx — Zero-OCR Re-Triage Existing Corpus Panel (`N01..N03` / `S-06`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports, ZERO `BpsCanvasViewport` imports.
 */
import { useState } from "preact/hooks";
import type { TriageReanalysisDiffViewDto } from "../types/api";
import { findSupplyWall1CurrencyViolation } from "../types/supplyPureGuards";

export interface CatalogReTriageControlsPanelProps {
  readonly batchId?: string | null;
  readonly activeRunId?: string | null;
  readonly diffView: TriageReanalysisDiffViewDto | null;
  readonly isRunning?: boolean;
  readonly isCommitting?: boolean;
  readonly errorMessage?: string | null;
  readonly onTriggerReanalysis: (params: {
    includeAlreadyTriaged: boolean;
    minConfidenceBps: number;
    rationale: string;
  }) => void;
  readonly onCommitReanalysis: (params: {
    runId: string;
    acceptedCandidateIds: string[];
    rejectedCandidateIds: string[];
    stewardNote: string;
  }) => void;
  readonly onCompareOverlapSideBySide?: (artifactId: string) => void;
}

export function CatalogReTriageControlsPanel(props: CatalogReTriageControlsPanelProps) {
  const {
    batchId = null,
    activeRunId = null,
    diffView,
    isRunning = false,
    isCommitting = false,
    errorMessage = null,
    onTriggerReanalysis,
    onCommitReanalysis,
    onCompareOverlapSideBySide,
  } = props;

  const [includeAlreadyTriaged, setIncludeAlreadyTriaged] = useState(true);
  const [minConfidenceBps, setMinConfidenceBps] = useState(8000);
  const [rationale, setRationale] = useState("");
  const [rejectedSet, setRejectedSet] = useState<Record<string, boolean>>({});
  const [stewardNote, setStewardNote] = useState("");

  const wall1Violation =
    findSupplyWall1CurrencyViolation(rationale) ?? findSupplyWall1CurrencyViolation(stewardNote);

  const toggleCandidate = (candidateId: string) => {
    setRejectedSet((prev) => ({
      ...prev,
      [candidateId]: !prev[candidateId],
    }));
  };

  const handleCommit = () => {
    const runId = diffView?.reanalysis_run_id ?? activeRunId;
    if (!runId || !diffView || wall1Violation || isCommitting) {
      return;
    }
    const acceptedCandidateIds: string[] = [];
    const rejectedCandidateIds: string[] = [];
    for (const c of diffView.candidate_diffs) {
      if (rejectedSet[c.candidate_id]) {
        rejectedCandidateIds.push(c.candidate_id);
      } else {
        acceptedCandidateIds.push(c.candidate_id);
      }
    }
    onCommitReanalysis({
      runId,
      acceptedCandidateIds,
      rejectedCandidateIds,
      stewardNote: stewardNote.trim(),
    });
  };

  return (
    <section class="glassbox-card" data-testid="catalog-re-triage-controls-panel">
      <div class="glassbox-card-header">
        <div>
          <h4>Re-Triage Existing Corpus (Rs. 0 OCR Spend)</h4>
          <p class="glassbox-muted">
            Re-evaluates cached optical anchors cleanly without calling Azure Document Intelligence.
            {batchId ? ` · Active batch: ${batchId}` : ""}
          </p>
        </div>
        <span class="glassbox-badge-ok" data-testid="retriage-zero-ocr-badge">
          ₹0 OCR Cost
        </span>
      </div>

      <div class="glassbox-form-stack">
        <div class="glassbox-row-2">
          <label class="glassbox-checkbox-row">
            <input
              type="checkbox"
              checked={includeAlreadyTriaged}
              onChange={(e) => setIncludeAlreadyTriaged((e.currentTarget as HTMLInputElement).checked)}
              data-testid="retriage-include-existing-checkbox"
            />
            <span>Include already-triaged artifacts</span>
          </label>
          <label class="glassbox-field">
            <span>Min Confidence (bps)</span>
            <input
              type="number"
              min={0}
              max={10000}
              step={100}
              value={minConfidenceBps}
              onInput={(e) =>
                setMinConfidenceBps(Number((e.currentTarget as HTMLInputElement).value) || 0)
              }
            />
          </label>
        </div>

        <label class="glassbox-field">
          <span>Re-Triage Rationale (Wall-1 clean)</span>
          <input
            type="text"
            value={rationale}
            onInput={(e) => setRationale((e.currentTarget as HTMLInputElement).value)}
            placeholder="e.g., Re-run after dialect synonym overlay"
          />
        </label>

        {wall1Violation && (
          <div class="glassbox-inline-error" role="alert">
            {wall1Violation}
          </div>
        )}

        <div>
          <button
            type="button"
            class="btn-primary btn-sm"
            disabled={isRunning || Boolean(wall1Violation)}
            onClick={() =>
              onTriggerReanalysis({
                includeAlreadyTriaged,
                minConfidenceBps,
                rationale: rationale.trim() || "Re-triage existing OCR pages at zero OCR cost.",
              })
            }
            data-testid="retriage-trigger-btn"
          >
            {isRunning ? "Running Zero-OCR Re-Triage..." : "Re-Triage Existing Pages"}
          </button>
        </div>
      </div>

      {errorMessage && (
        <div class="glassbox-inline-error" role="alert">
          {errorMessage}
        </div>
      )}

      {diffView && (
        <div class="glassbox-diff-box" data-testid="retriage-diff-summary">
          <div class="glassbox-metrics-strip">
            <span>Scanned: {diffView.summary.scanned_count}</span>
            <span>Upgraded: {diffView.summary.upgraded_count}</span>
            <span>Downgraded: {diffView.summary.downgraded_count}</span>
            <span>Unchanged: {diffView.summary.unchanged_count}</span>
            <span>OCR Spend: {diffView.summary.ocr_spend_micro_inr} µINR</span>
          </div>

          {diffView.candidate_diffs.length > 0 && (
            <ul class="glassbox-diff-list">
              {diffView.candidate_diffs.map((item) => {
                const isRejected = Boolean(rejectedSet[item.candidate_id]);
                return (
                  <li key={item.candidate_id} class="glassbox-diff-item">
                    <label class="glassbox-checkbox-row">
                      <input
                        type="checkbox"
                        checked={!isRejected}
                        onChange={() => toggleCandidate(item.candidate_id)}
                      />
                      <span>
                        <strong>{item.display_name ?? item.artifact_id}</strong>:{" "}
                        {item.prior_verdict} ({item.prior_confidence_bps} bps) →{" "}
                        {item.candidate_verdict} ({item.candidate_confidence_bps} bps) —{" "}
                        {item.reason_summary}
                      </span>
                    </label>
                    {onCompareOverlapSideBySide && (
                      <button
                        type="button"
                        class="btn-link btn-xs"
                        onClick={() => onCompareOverlapSideBySide(item.artifact_id)}
                      >
                        Compare Side-by-Side
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          <div class="glassbox-form-stack">
            <label class="glassbox-field">
              <span>Steward Commit Note</span>
              <input
                type="text"
                value={stewardNote}
                onInput={(e) => setStewardNote((e.currentTarget as HTMLInputElement).value)}
                placeholder="Optional steward note on committed re-triage deltas"
              />
            </label>
            <button
              type="button"
              class="btn-primary btn-sm"
              disabled={isCommitting || Boolean(wall1Violation) || !diffView.candidate_diffs.length}
              onClick={handleCommit}
              data-testid="retriage-commit-btn"
            >
              {isCommitting ? "Committing Re-Triage..." : "Commit Accepted Diffs"}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

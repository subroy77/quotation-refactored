/**
 * CompilerDiagnosticsInboxPanel.tsx — Compiler Diagnostic Proposals & Closed 6-Widget Family (`N08`/`N09`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports, ZERO `BpsCanvasViewport` imports.
 */
import { useState } from "preact/hooks";
import { ReasoningSuperscript } from "../../../components/ReasoningSuperscript";
import type {
  AdaptivePanelWidgetKind,
  CompilerDiagnosticProposalDto,
  FamilyGuildTraceSummaryDto,
} from "../../../types/api";
import { findSupplyWall1CurrencyViolation } from "../../../types/supplyPureGuards";

export interface CompilerDiagnosticsInboxPanelProps {
  readonly proposals: readonly CompilerDiagnosticProposalDto[];
  readonly isLoading?: boolean;
  readonly acceptingProposalId?: string | null;
  readonly errorMessage?: string | null;
  readonly familyTraces?: readonly FamilyGuildTraceSummaryDto[];
  readonly onRefresh?: () => void;
  readonly onAcceptProposal: (params: {
    proposalId: string;
    expectedFamilyEpoch: number;
    rationale: string;
    humanWitnessConfirmed: boolean;
  }) => void;
  readonly onAskSteer?: (familyCode: string, contextHint: string) => void;
  readonly onJumpToBbox?: (target: {
    artifactId: string;
    pageNumber: number;
    normBbox: [number, number, number, number];
    label: string;
  }) => void;
}

const WIDGET_KIND_LABELS: Record<AdaptivePanelWidgetKind, string> = {
  NUMERIC_FORMULA_PREVIEW: "Numeric Formula Preview",
  DECISION_TABLE_MATRIX: "Decision Table Matrix",
  STATUTORY_CERT_CHECKLIST: "Statutory Certificate Checklist",
  COUPLING_CLEARANCE_DIAGRAM: "Coupling Clearance Diagram",
  COUPLED_ACCESSORY_STACKUP: "Coupled Accessory Stackup",
  ENVELOPE_AND_RATING_CHECKER: "Envelope & Rating Checker",
};

function AdaptiveVerticalWidgetRenderer(props: {
  readonly widgetKind: AdaptivePanelWidgetKind;
  readonly payload: Record<string, unknown>;
}) {
  const { widgetKind, payload } = props;
  const entries = Object.entries(payload).slice(0, 8);

  if (widgetKind === "COUPLING_CLEARANCE_DIAGRAM") {
    return (
      <div class="glassbox-widget-box" data-widget-kind={widgetKind}>
        <div class="glassbox-widget-title">{WIDGET_KIND_LABELS[widgetKind]}</div>
        <svg viewBox="0 0 260 56" width="260" height="56" role="img" aria-label="Coupling clearance diagram">
          <rect x="8" y="10" width="96" height="36" rx="4" fill="#eff6ff" stroke="#2563eb" stroke-width="1.5" />
          <line x1="104" y1="28" x2="156" y2="28" stroke="#dc2626" stroke-width="2" stroke-dasharray="4 3" />
          <rect x="156" y="10" width="96" height="36" rx="4" fill="#ecfdf5" stroke="#059669" stroke-width="1.5" />
          <text x="56" y="32" text-anchor="middle" font-size="10" fill="#1e3a8a">Host Slice</text>
          <text x="130" y="20" text-anchor="middle" font-size="9" fill="#991b1b">Gap Spec</text>
          <text x="204" y="32" text-anchor="middle" font-size="10" fill="#065f46">Target Slice</text>
        </svg>
      </div>
    );
  }

  return (
    <div class="glassbox-widget-box" data-widget-kind={widgetKind}>
      <div class="glassbox-widget-title">{WIDGET_KIND_LABELS[widgetKind]}</div>
      {entries.length === 0 ? (
        <p class="glassbox-muted">No widget parameters attached.</p>
      ) : (
        <dl class="glassbox-kv-grid">
          {entries.map(([k, v]) => (
            <div key={k} class="glassbox-kv-row">
              <dt>{k}</dt>
              <dd>{typeof v === "string" || typeof v === "number" || typeof v === "boolean" ? String(v) : JSON.stringify(v)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

export function CompilerDiagnosticsInboxPanel(props: CompilerDiagnosticsInboxPanelProps) {
  const {
    proposals,
    isLoading = false,
    acceptingProposalId = null,
    errorMessage = null,
    familyTraces = [],
    onRefresh,
    onAcceptProposal,
    onAskSteer,
    onJumpToBbox,
  } = props;

  const traceByFamily = new Map(familyTraces.map((t) => [t.family_code.toUpperCase(), t]));

  const [rationales, setRationales] = useState<Record<string, string>>({});
  const [witnessConfirmedMap, setWitnessConfirmedMap] = useState<Record<string, boolean>>({});

  return (
    <section class="glassbox-card" data-testid="compiler-diagnostics-inbox-panel">
      <div class="glassbox-card-header">
        <div>
          <h4>Compiler Diagnostics Inbox ({proposals.length})</h4>
          <p class="glassbox-muted">
            Deterministic compiler gap proposals rendered via the closed 6-widget catalog.
          </p>
        </div>
        {onRefresh && (
          <button
            type="button"
            class="btn-secondary btn-sm"
            disabled={isLoading}
            onClick={onRefresh}
            data-testid="diagnostics-refresh-btn"
          >
            {isLoading ? "Refreshing..." : "Refresh Diagnostics"}
          </button>
        )}
      </div>

      {errorMessage && (
        <div class="glassbox-inline-error" role="alert">
          {errorMessage}
        </div>
      )}

      {proposals.length === 0 ? (
        <p class="glassbox-muted">Zero open compiler diagnostic proposals.</p>
      ) : (
        <div class="glassbox-proposal-list">
          {proposals.map((prop) => {
            const rationale = rationales[prop.proposal_id] ?? "";
            const witnessConfirmed = Boolean(witnessConfirmedMap[prop.proposal_id]);
            const wall1Violation = findSupplyWall1CurrencyViolation(rationale);
            const hasBbox =
              Boolean(prop.artifact_id) &&
              typeof prop.page_number === "number" &&
              Array.isArray(prop.norm_bbox) &&
              prop.norm_bbox.length === 4;

            return (
              <article
                key={prop.proposal_id}
                class="glassbox-proposal-card"
                data-testid={`diagnostic-proposal-${prop.proposal_id}`}
              >
                <div class="glassbox-alert-header">
                  <strong>
                    [{prop.severity}] {prop.diagnostic_code} — {prop.family_code}
                    <ReasoningSuperscript
                      familyCode={prop.family_code}
                      trace={traceByFamily.get(prop.family_code.toUpperCase()) ?? null}
                      summaryText={prop.summary}
                      onAskSteer={onAskSteer}
                    />
                  </strong>
                  <span class="glassbox-badge-muted">{prop.status}</span>
                </div>
                <p>{prop.summary}</p>

                <AdaptiveVerticalWidgetRenderer
                  widgetKind={prop.widget_kind}
                  payload={prop.widget_payload ?? {}}
                />

                <div class="glassbox-form-stack">
                  <label class="glassbox-field">
                    <span>Acceptance Rationale (Wall-1 clean)</span>
                    <input
                      type="text"
                      value={rationale}
                      onInput={(e) =>
                        setRationales((prev) => ({
                          ...prev,
                          [prop.proposal_id]: (e.currentTarget as HTMLInputElement).value,
                        }))
                      }
                      placeholder="Confirm premise verified against OEM page"
                    />
                  </label>
                  {wall1Violation && (
                    <div class="glassbox-inline-error" role="alert">
                      {wall1Violation}
                    </div>
                  )}
                  <label class="glassbox-checkbox-row" style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "12px" }}>
                    <input
                      type="checkbox"
                      checked={witnessConfirmed}
                      disabled={prop.status !== "OPEN" || acceptingProposalId === prop.proposal_id}
                      onChange={(e) =>
                        setWitnessConfirmedMap((prev) => ({
                          ...prev,
                          [prop.proposal_id]: (e.currentTarget as HTMLInputElement).checked,
                        }))
                      }
                      data-testid={`diagnostic-witness-${prop.proposal_id}`}
                    />
                    <span>I have verified this premise directly against the cited OEM brochure page</span>
                  </label>
                  <div class="glassbox-header-actions">
                    {hasBbox && onJumpToBbox && prop.artifact_id && prop.norm_bbox && (
                      <button
                        type="button"
                        class="btn-link btn-sm"
                        onClick={() =>
                          onJumpToBbox({
                            artifactId: prop.artifact_id!,
                            pageNumber: prop.page_number!,
                            normBbox: prop.norm_bbox!,
                            label: prop.diagnostic_code,
                          })
                        }
                      >
                        Jump to PDF p.{prop.page_number}
                      </button>
                    )}
                    <button
                      type="button"
                      class="btn-primary btn-sm"
                      disabled={
                        prop.status !== "OPEN" ||
                        acceptingProposalId === prop.proposal_id ||
                        Boolean(wall1Violation) ||
                        !witnessConfirmed
                      }
                      onClick={() =>
                        onAcceptProposal({
                          proposalId: prop.proposal_id,
                          expectedFamilyEpoch: prop.expected_family_epoch ?? 1,
                          rationale: rationale.trim() || `Accept diagnostic ${prop.diagnostic_code}`,
                          humanWitnessConfirmed: true,
                        })
                      }
                      data-testid={`diagnostic-accept-${prop.proposal_id}`}
                    >
                      {acceptingProposalId === prop.proposal_id
                        ? "Committing Overlay..."
                        : "Accept Diagnostic Proposal"}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

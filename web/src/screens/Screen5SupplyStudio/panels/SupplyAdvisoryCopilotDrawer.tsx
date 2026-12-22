/**
 * SupplyAdvisoryCopilotDrawer.tsx — Grounded Supply Advisory Copilot (`N13` / `Q-SS-52` / `S-06`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports, ZERO autonomous apply/mutation buttons.
 * Enforces `SAFETY_APPROVER` read-only Mode 1-2 constraint, 5-value `SafetyWhatIfSimulationMode`,
 * Wall-1 commercial-rate hygiene via `findSupplyWall1CurrencyViolation`, and `UNVERIFIED_ABSTAIN`.
 */
import { useState } from "preact/hooks";
import type {
  PersonaLensSelection,
  SafetyWhatIfSimulationMode,
  SupplyAdvisoryMode,
  SupplyAdvisoryResponseDto,
} from "../../../types/api";
import { findSupplyWall1CurrencyViolation } from "../../../types/supplyPureGuards";

export interface SupplyAdvisoryCopilotDrawerProps {
  readonly isOpen: boolean;
  readonly activeFamilyCode: string;
  readonly expectedFamilyEpoch?: number | null;
  readonly personaLens: PersonaLensSelection;
  readonly isSubmitting?: boolean;
  readonly response?: SupplyAdvisoryResponseDto | null;
  readonly errorMessage?: string | null;
  readonly onClose: () => void;
  readonly onAskAdvisory: (params: {
    familyCode: string;
    questionText: string;
    advisoryMode: SupplyAdvisoryMode;
    simulationMode: SafetyWhatIfSimulationMode;
    includeCriticVerification: boolean;
  }) => void;
  readonly onJumpToBbox?: (target: {
    artifactId: string;
    pageNumber: number;
    label: string;
  }) => void;
}

const SIMULATION_MODES: readonly SafetyWhatIfSimulationMode[] = [
  "ALL",
  "PT_ENVELOPE",
  "CORROSION",
  "BORE_AND_FLANGE",
  "STATUTORY_COMPLIANCE",
];

export function SupplyAdvisoryCopilotDrawer(props: SupplyAdvisoryCopilotDrawerProps) {
  const {
    isOpen,
    activeFamilyCode,
    expectedFamilyEpoch = null,
    personaLens,
    isSubmitting = false,
    response = null,
    errorMessage = null,
    onClose,
    onAskAdvisory,
    onJumpToBbox,
  } = props;

  const isSafetyApproverReadOnly = personaLens === "SAFETY_APPROVER";
  const allowedModes: readonly SupplyAdvisoryMode[] = isSafetyApproverReadOnly
    ? ["SCHEMA_QUERY", "PRE_MUTATION_WHAT_IF"]
    : ["SCHEMA_QUERY", "PRE_MUTATION_WHAT_IF", "RULE_CRITIC"];

  const [advisoryMode, setAdvisoryMode] = useState<SupplyAdvisoryMode>("SCHEMA_QUERY");
  const [simulationMode, setSimulationMode] = useState<SafetyWhatIfSimulationMode>("ALL");
  const [questionText, setQuestionText] = useState("");
  const [includeCritic, setIncludeCritic] = useState(true);

  if (!isOpen) {
    return null;
  }

  const effectiveMode: SupplyAdvisoryMode = allowedModes.includes(advisoryMode)
    ? advisoryMode
    : "SCHEMA_QUERY";
  const wall1Violation = findSupplyWall1CurrencyViolation(questionText);

  const handleSubmit = (ev: Event) => {
    ev.preventDefault();
    if (!questionText.trim() || wall1Violation || isSubmitting) {
      return;
    }
    onAskAdvisory({
      familyCode: activeFamilyCode,
      questionText: questionText.trim(),
      advisoryMode: effectiveMode,
      simulationMode,
      includeCriticVerification: includeCritic,
    });
  };

  return (
    <aside
      class="glassbox-drawer"
      aria-label="Grounded Supply Advisory Copilot"
      data-testid="supply-advisory-copilot-drawer"
    >
      <div class="glassbox-drawer-header">
        <div>
          <h3>Supply Advisory Copilot (Read-Only Grounded Reasoning)</h3>
          <p class="glassbox-muted">
            Family: <strong>{activeFamilyCode}</strong>
            {expectedFamilyEpoch !== null ? ` · Epoch ${expectedFamilyEpoch}` : ""}
            {isSafetyApproverReadOnly
              ? " · SAFETY_APPROVER locked to Modes 1–2 (Schema / Pre-Mutation What-If)"
              : ""}
          </p>
        </div>
        <button
          type="button"
          class="btn-secondary btn-sm"
          onClick={onClose}
          data-testid="advisory-drawer-close-btn"
        >
          Close
        </button>
      </div>

      <form onSubmit={handleSubmit} class="glassbox-form-stack">
        <div class="glassbox-row-2">
          <label class="glassbox-field">
            <span>Advisory Mode</span>
            <select
              value={effectiveMode}
              onChange={(e) => setAdvisoryMode((e.currentTarget as HTMLSelectElement).value as SupplyAdvisoryMode)}
              data-testid="advisory-mode-select"
            >
              {allowedModes.map((mode) => (
                <option key={mode} value={mode}>
                  {mode}
                </option>
              ))}
            </select>
          </label>

          <label class="glassbox-field">
            <span>Safety Simulation Scope</span>
            <select
              value={simulationMode}
              onChange={(e) =>
                setSimulationMode(
                  (e.currentTarget as HTMLSelectElement).value as SafetyWhatIfSimulationMode
                )
              }
              data-testid="advisory-safety-mode-select"
            >
              {SIMULATION_MODES.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label class="glassbox-field">
          <span>Engineering / Schema Question (Zero Commercial Rates — Wall-1)</span>
          <textarea
            rows={3}
            value={questionText}
            onInput={(e) => setQuestionText((e.currentTarget as HTMLTextAreaElement).value)}
            placeholder="Ask how slots interact, trace a safety rule boundary, or simulate an engineering change..."
            data-testid="advisory-question-input"
          />
        </label>

        {wall1Violation && (
          <div class="glassbox-inline-error" role="alert" data-testid="advisory-wall1-violation">
            {wall1Violation}
          </div>
        )}

        <label class="glassbox-checkbox-row">
          <input
            type="checkbox"
            checked={includeCritic}
            onChange={(e) => setIncludeCritic((e.currentTarget as HTMLInputElement).checked)}
          />
          <span>Require grounded Critic citation audit before emitting answer</span>
        </label>

        <div class="glassbox-header-actions">
          <button
            type="submit"
            class="btn-primary btn-sm"
            disabled={isSubmitting || Boolean(wall1Violation) || !questionText.trim()}
            data-testid="advisory-submit-btn"
          >
            {isSubmitting ? "Consulting Grounded Copilot..." : "Ask Grounded Copilot"}
          </button>
        </div>
      </form>

      {errorMessage && (
        <div class="glassbox-inline-error" role="alert">
          {errorMessage}
        </div>
      )}

      {response && (
        <div class="glassbox-advisory-result" data-testid="advisory-response-card">
          {response.verdict_status === "UNVERIFIED_ABSTAIN" ? (
            <div class="glassbox-alert-banner glassbox-alert-warning" data-testid="advisory-abstain-banner">
              <strong>UNVERIFIED_ABSTAIN — Grounded Citation Absent</strong>
              <p>{response.abstain_reason ?? response.answer_markdown}</p>
            </div>
          ) : (
            <div class="glassbox-advisory-answer">
              <span class="glassbox-badge-ok">VERIFIED_GROUNDED</span>
              <p>{response.answer_markdown}</p>
            </div>
          )}

          {response.citations.length > 0 && (
            <div class="glassbox-citations-list">
              <h5>Evidence Citations ({response.citations.length})</h5>
              <ul>
                {response.citations.map((cit) => (
                  <li key={cit.citation_id}>
                    <span>{cit.excerpt}</span>
                    {cit.artifact_id && typeof cit.page_number === "number" && onJumpToBbox && (
                      <button
                        type="button"
                        class="btn-link btn-xs"
                        onClick={() =>
                          onJumpToBbox({
                            artifactId: cit.artifact_id!,
                            pageNumber: cit.page_number!,
                            label: cit.anchor_id ?? cit.citation_id,
                          })
                        }
                      >
                        Jump p.{cit.page_number}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {response.critic_findings && response.critic_findings.length > 0 && (
            <details>
              <summary>Critic Verification Findings ({response.critic_findings.length})</summary>
              <ul>
                {response.critic_findings.map((finding, idx) => (
                  <li key={`${idx}-${finding.slice(0, 16)}`}>{finding}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </aside>
  );
}

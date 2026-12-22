/**
 * Props-Pure `RuleStudioDrawer` (`web/src/screens/Screen5SupplyStudio/panels/RuleStudioDrawer.tsx` — `Q-SS-26`).
 *
 * Bijective `5`-Intent Sentence-Pill Builder ⇄ `Ask Copilot to Draft Pills` (`25%` Supply Batch Pool)
 * + Mandatory `4`-Point Boundary Witness Confirmation Gate (`Lane 1` vs `Lane 2 PENDING_SAFETY_COUNTERSIGN`).
 * Strictly props-pure (`CA-09.5` panel contract).
 */

import { useState } from "preact/hooks";
import type {
  PendingOrActiveStewardOverlayDto,
  RuleBoundaryWitnessCaseDto,
  RuleSentencePillProjectionDto,
} from "../../../types/api";

export interface RuleStudioDrawerProps {
  open: boolean;
  canCurate: boolean;
  defaultFamilyCode?: string;
  onClose: () => void;
  onDraftWithCopilot: (params: {
    familyCode: string;
    instruction: string;
  }) => Promise<{
    pill: RuleSentencePillProjectionDto;
    witnesses: RuleBoundaryWitnessCaseDto[];
  }>;
  onStageRule: (params: {
    pill: RuleSentencePillProjectionDto;
    authoredViaMode: string;
    humanWitnessConfirmed: boolean;
  }) => Promise<PendingOrActiveStewardOverlayDto>;
}

export function RuleStudioDrawer(props: RuleStudioDrawerProps) {
  const { open, canCurate, defaultFamilyCode = "", onClose, onDraftWithCopilot, onStageRule } = props;

  const [familyCode, setFamilyCode] = useState<string>(defaultFamilyCode);
  const [intentKind, setIntentKind] = useState<string>("CLAMP_PROCESS_OR_SPAN_BOUND");
  const [copilotPrompt, setCopilotPrompt] = useState<string>(
    "For selected family block incompatible combo above 1500 mm except SS304"
  );
  const [authoredViaMode, setAuthoredViaMode] = useState<string>("DIRECT_PILL_BUILDER_RS0");
  const [pill, setPill] = useState<RuleSentencePillProjectionDto>({
    family_code: defaultFamilyCode,
    intent_kind: "CLAMP_PROCESS_OR_SPAN_BOUND",
    slot_conditions: [{ slot_id: "chamber_moc", is_negated_except: true, selected_tokens: ["SS304"] }],
    threshold_conditions: [
      { source_var_key: "center_to_center_mm", operator: ">", threshold_value: "1500", unit_symbol: "mm" },
    ],
    consequent_note_or_token: "Restrict long tubular span > 1500 mm to rigid chamber MOC",
    target_or_blame_slot_ids: ["chamber_moc"],
    eligible_substrate_tokens: ["SS316", "PP"],
    adds_mandatory_slot_token: false,
  });
  const [witnesses, setWitnesses] = useState<RuleBoundaryWitnessCaseDto[]>([]);
  const [witnessConfirmed, setWitnessConfirmed] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [localError, setLocalError] = useState<string | null>(null);

  if (!open) {
    return null;
  }

  const isLane2Safety =
    pill.intent_kind === "BLOCK_INCOMPATIBLE_COMBO" ||
    pill.intent_kind === "CLAMP_PROCESS_OR_SPAN_BOUND" ||
    pill.intent_kind === "INVITE_CUSTOM_ESCAPE_O";

  async function handleAskCopilot(): Promise<void> {
    setBusy(true);
    setLocalError(null);
    setWitnessConfirmed(false);
    try {
      const res = await onDraftWithCopilot({
        familyCode,
        instruction: copilotPrompt,
      });
      setPill(res.pill);
      setIntentKind(res.pill.intent_kind);
      setWitnesses(res.witnesses);
      setAuthoredViaMode("COPILOT_DRAFTED_AND_PILL_VERIFIED");
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCommitOverlay(): Promise<void> {
    setBusy(true);
    setLocalError(null);
    try {
      await onStageRule({
        pill: { ...pill, family_code: familyCode, intent_kind: intentKind },
        authoredViaMode,
        humanWitnessConfirmed: witnessConfirmed,
      });
      onClose();
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      class="ap-card"
      style={{ padding: "18px 20px", border: "1px solid rgba(0,113,227,0.28)" }}
      data-testid="steward-rule-studio-drawer"
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "12px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>
            Sentence-Pill Rule Studio &amp; 25%-Pool Copilot ({isLane2Safety ? "Lane 2 · Pending Safety Countersign" : "Lane 1 · Steward Routine"})
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Deterministic 5-Intent Pill Grammar · Zero raw DRG JSON editing · Mandatory 4-Point Boundary Witness Gate
          </div>
        </div>
        <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onClose}>
          Close Drawer
        </button>
      </div>

      {localError && (
        <div style={{ padding: "9px 12px", borderRadius: "8px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12px", marginBottom: "10px" }}>
          {localError}
        </div>
      )}

      {/* Copilot Natural-Language Assist Row */}
      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "12px" }}>
        <input
          type="text"
          class="ap-input"
          placeholder="Family code"
          value={familyCode}
          onInput={(e) => setFamilyCode((e.target as HTMLInputElement).value.toUpperCase())}
          style={{ width: "104px" }}
          aria-label="Target Family Code"
        />
        <select
          class="ap-select"
          value={intentKind}
          onChange={(e) => {
            const v = (e.target as HTMLSelectElement).value;
            setIntentKind(v);
            setPill((prev) => ({ ...prev, intent_kind: v }));
            setWitnessConfirmed(false);
          }}
        >
          <option value="BLOCK_INCOMPATIBLE_COMBO">1 · Block Incompatible Combo (Lane 2)</option>
          <option value="CLAMP_PROCESS_OR_SPAN_BOUND">2 · Clamp Process / Span Bound (Lane 2)</option>
          <option value="ADD_MANDATORY_NOTE_OR_OPTION">3 · Add Mandatory Note / Option (Lane 1)</option>
          <option value="REQUIRE_COMPANION_INSTRUMENT">4 · Require Companion Instrument (Lane 1)</option>
          <option value="INVITE_CUSTOM_ESCAPE_O">5 · Invite Custom Escape &apos;O&apos; (Lane 2)</option>
        </select>
        <input
          type="text"
          data-testid="copilot-rule-instruction-input"
          class="ap-input"
          value={copilotPrompt}
          onInput={(e) => setCopilotPrompt((e.target as HTMLInputElement).value)}
          style={{ flex: "1 1 280px" }}
          placeholder="Plain-English shop rule for Copilot to draft into Sentence-Pills…"
        />
        <button
          type="button"
          data-testid="ask-copilot-draft-pills-btn"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={!canCurate || busy}
          onClick={() => void handleAskCopilot()}
        >
          {busy ? "Drafting…" : "✨ Ask Copilot to Draft Pills"}
        </button>
      </div>

      {/* Rendered Sentence-Pill Summary & 4-Point Boundary Witness Table */}
      <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", fontSize: "12.5px", marginBottom: "12px" }}>
        <strong>Bijective Sentence-Pill Preview:</strong> WHEN <code>{familyCode}</code>{" "}
        {pill.slot_conditions.map((sc) => `${sc.slot_id} ${sc.is_negated_except ? "NOT IN" : "IN"} [${sc.selected_tokens.join(",")}]`).join(" AND ")}{" "}
        {pill.threshold_conditions.map((tc) => `AND ${tc.source_var_key} ${tc.operator} ${tc.threshold_value} ${tc.unit_symbol}`).join(" ")} →{" "}
        <strong>{intentKind}</strong>: {pill.consequent_note_or_token}
      </div>

      {witnesses.length > 0 && (
        <div style={{ marginBottom: "12px", overflowX: "auto" }} data-testid="rule-boundary-witness-table">
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
            <thead>
              <tr style={{ textAlign: "left", color: "#6E6E73", borderBottom: "1px solid rgba(0,0,0,0.08)" }}>
                <th style={{ padding: "6px 8px" }}>Witness Case</th>
                <th style={{ padding: "6px 8px" }}>Inputs</th>
                <th style={{ padding: "6px 8px" }}>Expected Modality</th>
              </tr>
            </thead>
            <tbody>
              {witnesses.map((w) => (
                <tr key={w.witness_label} style={{ borderBottom: "1px solid rgba(0,0,0,0.05)" }}>
                  <td style={{ padding: "6px 8px", fontWeight: 600 }}>{w.witness_label}</td>
                  <td style={{ padding: "6px 8px" }}>{w.sample_inputs_summary}</td>
                  <td style={{ padding: "6px 8px" }}>
                    <code>{w.resulting_outcome_text}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
        <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "12.5px", fontWeight: 500 }}>
          <input
            type="checkbox"
            data-testid="confirm-four-witnesses-checkbox"
            checked={witnessConfirmed}
            onChange={(e) => setWitnessConfirmed((e.target as HTMLInputElement).checked)}
          />
          <span>I verified all 4 boundary witness cases (Exact Cut-In, Pass, Fail &amp; Unrelated)</span>
        </label>

        <button
          type="button"
          data-testid="stage-steward-rule-btn"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={!canCurate || !witnessConfirmed || busy}
          onClick={() => void handleCommitOverlay()}
        >
          {isLane2Safety ? "Stage for Safety Approver Co-Sign (Lane 2)" : "Activate Steward Rule (Lane 1)"}
        </button>
      </div>
    </section>
  );
}

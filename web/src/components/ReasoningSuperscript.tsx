/**
 * Shared Indigo `✦` Guild Reasoning Superscript & Provenance Popover (`FR-09C-03`).
 * Props-only (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 */

import { useState } from "preact/hooks";
import type { FamilyGuildTraceSummaryDto } from "../types/api";

export interface ReasoningSuperscriptProps {
  readonly familyCode: string;
  readonly trace: FamilyGuildTraceSummaryDto | null;
  readonly summaryText?: string;
  readonly onJumpToAnchor?: (anchorId: string, unitIndex: number, bboxBps: Record<string, number>) => void;
  readonly onAskSteer?: (familyCode: string, contextHint: string) => void;
  readonly testId?: string;
}

const STEP_LABELS: Record<string, string> = {
  S0_SIEVE: "S0 Deterministic Sieve",
  S1_VISION_2A_2B: "S1 300-DPI Vision",
  S2_GRAMMAR_AGENT_3: "S2 Grammar & Joins",
  S3_COMPILER_AGENT_4: "S3 Verified CEGAR",
  S4_CRITIC_AGENT_5: "S4 3-Strip Blind Critic",
};

export function ReasoningSuperscript(props: ReasoningSuperscriptProps) {
  const { familyCode, trace, summaryText, onJumpToAnchor, onAskSteer, testId = "guild-reasoning-sup" } = props;
  const [open, setOpen] = useState(false);

  const steps = trace?.steps ?? [];
  const anchors = trace?.anchor_refs ?? [];
  const provenanceLabel =
    trace?.engine_provenance === "NEURO_SYMBOLIC_GUILD" ? "6-Agent Guild" : "Deterministic Compiler";

  return (
    <span style={{ display: "inline-block", position: "relative", verticalAlign: "baseline" }}>
      <button
        type="button"
        data-testid={testId}
        aria-expanded={open}
        aria-label={`Inspect Guild reasoning trace for ${familyCode}`}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: "3px",
          padding: "1px 7px",
          borderRadius: "999px",
          border: "1px solid rgba(79, 70, 229, 0.35)",
          background: open ? "#4338CA" : "#EEF2FF",
          color: open ? "#FFFFFF" : "#4338CA",
          fontSize: "10.5px",
          fontWeight: 700,
          cursor: "pointer",
          verticalAlign: "super",
          marginLeft: "4px",
        }}
      >
        <span>✦</span>
        <span>Reasoning</span>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={`Guild Reasoning for ${familyCode}`}
          data-testid="guild-reasoning-popover"
          onClick={(e) => e.stopPropagation()}
          style={{
            position: "relative",
            zIndex: 35,
            marginTop: "6px",
            minWidth: "280px",
            maxWidth: "430px",
            padding: "12px 14px",
            borderRadius: "12px",
            border: "1px solid rgba(79, 70, 229, 0.24)",
            background: "#FFFFFF",
            boxShadow: "0 12px 30px rgba(15, 23, 42, 0.14)",
            fontSize: "12px",
            color: "#1D1D1F",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
            <strong style={{ fontSize: "12.5px", color: "#312E81" }}>
              ✦ {familyCode} · {provenanceLabel}
            </strong>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" style={{ padding: "1px 7px", fontSize: "11px" }} onClick={() => setOpen(false)}>
              Close
            </button>
          </div>

          {summaryText && <div style={{ color: "#424245", lineHeight: 1.4 }}>{summaryText}</div>}

          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", fontSize: "11px", color: "#6E6E73" }}>
            <span>Status: <strong>{trace?.run_status ?? "NO_GUILD_RUN"}</strong></span>
            <span>CEGAR Turns: <strong>{trace?.cegar_turns_total ?? 0}</strong></span>
            {trace?.trace_id && <code style={{ fontFamily: "var(--ap-mono)", fontSize: "10.5px" }}>trace:{trace.trace_id.slice(0, 12)}</code>}
          </div>

          {steps.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              {steps.map((st) => (
                <div key={st.step_code} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "4px 8px", borderRadius: "7px", background: "#F5F5F7", fontSize: "11px" }}>
                  <span>{STEP_LABELS[st.step_code] ?? st.step_code}</span>
                  <span style={{ fontWeight: 700, color: st.step_status === "VERIFIED" ? "#15803D" : "#4338CA" }}>
                    {st.step_status} ({st.cegar_turns_used})
                  </span>
                </div>
              ))}
            </div>
          )}

          {anchors.length > 0 && onJumpToAnchor && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "5px" }}>
              {anchors.slice(0, 6).map((anc) => (
                <button key={anc.anchor_id} type="button" class="ap-btn ap-btn-ghost ap-btn-sm" style={{ fontSize: "10.5px", padding: "2px 7px" }} onClick={() => onJumpToAnchor(anc.anchor_id, anc.unit_index, anc.bbox_bps)}>
                  [u.{anc.unit_index} bbox]
                </button>
              ))}
            </div>
          )}

          {onAskSteer && (
            <div style={{ display: "flex", justifyContent: "flex-end", paddingTop: "4px", borderTop: "1px solid rgba(0,0,0,0.06)" }}>
              <button
                type="button"
                class="ap-btn ap-btn-secondary ap-btn-sm"
                data-testid="guild-reasoning-ask-steer-btn"
                onClick={() => {
                  setOpen(false);
                  onAskSteer(familyCode, summaryText ?? `Review ${familyCode} Guild checkpoints and verify rule fit.`);
                }}
              >
                Ask / Steer Copilot (No Auto-Seal)
              </button>
            </div>
          )}
        </div>
      )}
    </span>
  );
}

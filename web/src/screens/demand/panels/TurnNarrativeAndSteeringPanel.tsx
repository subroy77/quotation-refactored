/**
 * Leaf Panel #1 — Turn Narrative, Pace Mode, Attribution Controls & Steering Bar
 * (`web/src/screens/demand/panels/TurnNarrativeAndSteeringPanel.tsx`, `<= 360` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls, 0 browser storage.
 * Hosts migrated `LM-SPA-01` `data-testid="overlay-citation-badge"` anchor (`D-06 § 4.4`).
 */

import { useState } from "preact/hooks";
import type {
  CopilotPaceMode,
  OccTurnConflictDetailDto,
  SpatialEvidenceCitationDto,
  SteeringCommandKind,
  TurnGlassboxEnvelopeDto,
} from "../../../types/demandGlassbox";
import { findWall1CurrencyViolation } from "../../../types/demandGlassbox";

export interface TurnNarrativeAndSteeringPanelProps {
  readonly envelope: TurnGlassboxEnvelopeDto;
  readonly paceMode: CopilotPaceMode;
  readonly activeConflict: OccTurnConflictDetailDto | null;
  readonly busy: boolean;
  readonly onSelectPaceMode: (nextMode: CopilotPaceMode) => void;
  readonly onJumpToEvidence: (citation: SpatialEvidenceCitationDto) => void;
  readonly onToggleAttributionExclusion: (sourceRecordId: string, exclude: boolean) => void;
  readonly onSubmitSteeringDirective: (
    kind: SteeringCommandKind,
    targetGroupIds: readonly string[],
    note: string
  ) => void;
  readonly onResolveOccConflict: (strategy: "ACCEPT_SERVER" | "REAPPLY_AFTER_DIFF") => void;
}

const STEERING_OPTIONS: ReadonlyArray<{ readonly kind: SteeringCommandKind; readonly label: string }> = [
  { kind: "SET_GROUP_MATERIAL_PREFERENCE", label: "Set Wetted Material Preference" },
  { kind: "APPLY_PARTNER_SPEC_PROFILE", label: "Apply EPC / Consultant Spec Profile" },
  { kind: "EXCLUDE_OUT_OF_PORTFOLIO_GROUPS", label: "Exclude Out-of-Portfolio Groups" },
  { kind: "SPLIT_STALLED_GROUPS_TO_SEPARATE_LOT", label: "Split Stalled Groups to Separate Lot" },
  { kind: "EXCLUDE_PRECEDENT_FOR_ENQUIRY", label: "Exclude Precedent for This Enquiry" },
  { kind: "SET_PACE_MODE", label: "Persist Co-Pilot Pace Mode" },
];

export function TurnNarrativeAndSteeringPanel(props: TurnNarrativeAndSteeringPanelProps) {
  const {
    envelope,
    paceMode,
    activeConflict,
    busy,
    onSelectPaceMode,
    onJumpToEvidence,
    onToggleAttributionExclusion,
    onSubmitSteeringDirective,
    onResolveOccConflict,
  } = props;

  const [steeringKind, setSteeringKind] = useState<SteeringCommandKind>(
    "SET_GROUP_MATERIAL_PREFERENCE"
  );
  const [targetGroupsCsv, setTargetGroupsCsv] = useState<string>("");
  const [steeringNote, setSteeringNote] = useState<string>("");
  const [wall1Violation, setWall1Violation] = useState<string | null>(null);

  const v = envelope.v_live;

  function handleDirectiveSubmit(): void {
    const leak = findWall1CurrencyViolation(steeringNote);
    if (leak) {
      setWall1Violation(`Wall 1 blocked currency/pricing token "${leak}" in steering directive.`);
      return;
    }
    setWall1Violation(null);
    const groups = targetGroupsCsv
      .split(",")
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    onSubmitSteeringDirective(steeringKind, groups, steeringNote.trim());
    setSteeringNote("");
  }

  return (
    <section
      class="ap-card"
      data-testid="turn-narrative-and-steering-panel"
      style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "12px" }}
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
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Turn #{envelope.turn_seq} Glassbox Narrative · <code>{envelope.turn_status}</code>
          </h3>
          <div class="ap-tabular" style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "3px" }}>
            V_live=({v.v_intake},{v.v_compliance},{v.v_bom},{v.v_sourcing},{v.v_pricing},{v.v_terms},{v.v_proposal})
            {" · "}Prose Gate: <code>{envelope.prose_gate_status ?? "DETERMINISTIC_TEMPLATE_ONLY"}</code>
            {envelope.committed_wal_lsn ? ` · LSN ${envelope.committed_wal_lsn}` : ""}
          </div>
        </div>

        <div class="ap-seg" role="group" aria-label="Co-Pilot Pace Mode">
          <button
            type="button"
            class={`ap-seg-btn ${paceMode === "GUIDED_COPILOT" ? "active" : ""}`}
            disabled={busy}
            onClick={() => onSelectPaceMode("GUIDED_COPILOT")}
          >
            Guided Co-Pilot
          </button>
          <button
            type="button"
            class={`ap-seg-btn ${paceMode === "EXPRESS_AUTO_ADVANCE" ? "active" : ""}`}
            disabled={busy}
            onClick={() => onSelectPaceMode("EXPRESS_AUTO_ADVANCE")}
          >
            Express Auto-Advance
          </button>
        </div>
      </div>

      {activeConflict && (
        <div
          role="alert"
          data-testid="occ-turn-conflict-banner"
          style={{
            padding: "11px 13px",
            borderRadius: "10px",
            background: "#FEF2F2",
            border: "1px solid rgba(215, 0, 21, 0.24)",
            color: "#991B1B",
            fontSize: "12px",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          <div>
            <strong>409 Concurrency Conflict ({activeConflict.conflict_code}):</strong> Server at turn #
            {activeConflict.server_turn_seq} (epoch {activeConflict.server_preemption_epoch}).
            {activeConflict.conflicting_spec_group_ids.length > 0
              ? ` Overlapping groups: ${activeConflict.conflicting_spec_group_ids.join(", ")}.`
              : " Review diff before applying."}
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              disabled={busy}
              onClick={() => onResolveOccConflict("ACCEPT_SERVER")}
            >
              Accept Server State
            </button>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              disabled={busy}
              onClick={() => onResolveOccConflict("REAPPLY_AFTER_DIFF")}
            >
              Re-Apply After Diff Review
            </button>
          </div>
        </div>
      )}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
          gap: "10px",
        }}
      >
        <div style={{ padding: "11px 13px", borderRadius: "10px", background: "#F5F5F7" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#424245", marginBottom: "6px" }}>
            What the Engine Just Verified ({envelope.what_agent_just_did.length})
          </div>
          <ul style={{ margin: 0, paddingLeft: "16px", fontSize: "12px", color: "#1D1D1F", lineHeight: 1.5 }}>
            {envelope.what_agent_just_did.length === 0 ? (
              <li style={{ color: "#6E6E73" }}>Awaiting initial synthesis turn receipt.</li>
            ) : (
              envelope.what_agent_just_did.map((bullet, idx) => <li key={idx}>{bullet}</li>)
            )}
          </ul>
        </div>

        <div style={{ padding: "11px 13px", borderRadius: "10px", background: "#FBFBFD", border: "1px solid var(--ap-border)" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#424245", marginBottom: "6px" }}>
            Next Deterministic Step
          </div>
          <div style={{ fontSize: "12.5px", color: "#1D1D1F", lineHeight: 1.5 }}>
            {envelope.what_agent_plans_next || "Ready for engineer review and Stage S8 release check."}
          </div>
          {envelope.ungrounded_tokens_rejected && envelope.ungrounded_tokens_rejected.length > 0 && (
            <div style={{ marginTop: "6px", fontSize: "11.5px", color: "#B45309" }}>
              Fact-Bound Gate scrubbed {envelope.ungrounded_tokens_rejected.length} ungrounded token(s).
            </div>
          )}
        </div>
      </div>

      {envelope.applied_feedback_learnings.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#6E6E73" }}>
            Applied Governance Overlays, Playbooks &amp; Precedents ({envelope.applied_feedback_learnings.length})
          </div>
          {envelope.applied_feedback_learnings.map((attr) => {
            const excluded = attr.control_state === "EXCLUDED_FOR_THIS_ENQUIRY";
            return (
              <div
                key={attr.source_record_id}
                data-testid="overlay-citation-badge"
                style={{
                  padding: "8px 11px",
                  borderRadius: "9px",
                  background: excluded ? "#F5F5F7" : "#EBF5FF",
                  border: `1px solid ${excluded ? "rgba(0,0,0,0.08)" : "#BFDBFE"}`,
                  color: excluded ? "#6E6E73" : "#1E3A8A",
                  fontSize: "12px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "10px",
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong>{attr.title}</strong> ({attr.attribution_kind}) — {attr.effect_summary}
                  {attr.overlay_badge && (
                    <span style={{ marginLeft: "6px", fontSize: "11px" }}>
                      [{attr.overlay_badge.steward_role_badge} · Ed25519 #
                      {attr.overlay_badge.ed25519_sig_prefix16}]
                    </span>
                  )}
                </div>
                {attr.engineer_exclusion_allowed && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={busy}
                    onClick={() => onToggleAttributionExclusion(attr.source_record_id, !excluded)}
                  >
                    {excluded ? "Re-Enable" : "Exclude for Enquiry"}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}

      {envelope.causal_citations.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", alignItems: "center" }}>
          <span style={{ fontSize: "11.5px", fontWeight: 600, color: "#6E6E73" }}>Evidence Jump:</span>
          {envelope.causal_citations.slice(0, 6).map((cit, idx) => (
            <button
              key={`${cit.document_id}-${cit.page_number}-${idx}`}
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              onClick={() => onJumpToEvidence(cit)}
              title={cit.verbatim_excerpt}
            >
              {cit.source_kind === "BUYER_ARTIFACT" ? "RFQ" : "Catalog"} p.{cit.page_number} ·{" "}
              {(cit.calibrated_conf_bps / 100).toFixed(1)}%
            </button>
          ))}
        </div>
      )}

      <div
        style={{
          paddingTop: "10px",
          borderTop: "1px solid var(--ap-hairline)",
          display: "flex",
          flexDirection: "column",
          gap: "8px",
        }}
      >
        <div style={{ fontSize: "12px", fontWeight: 600, color: "#424245" }}>
          Engineer Steering Directive (Wall-1 Currency Guard Active)
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
          <select
            aria-label="Steering directive kind"
            class="ap-select"
            value={steeringKind}
            disabled={busy}
            onChange={(e) => setSteeringKind((e.target as HTMLSelectElement).value as SteeringCommandKind)}
          >
            {STEERING_OPTIONS.map((opt) => (
              <option key={opt.kind} value={opt.kind}>
                {opt.label}
              </option>
            ))}
          </select>
          <input
            type="text"
            class="ap-input"
            placeholder="Target spec groups (comma-separated, optional)"
            value={targetGroupsCsv}
            disabled={busy}
            onInput={(e) => setTargetGroupsCsv((e.target as HTMLInputElement).value)}
            style={{ width: "210px", fontSize: "12px" }}
          />
          <input
            type="text"
            class="ap-input"
            placeholder="Engineering note (e.g. RS485 Modbus RTU, SS316L wetted)…"
            value={steeringNote}
            disabled={busy}
            onInput={(e) => setSteeringNote((e.target as HTMLInputElement).value)}
            style={{ flex: "1 1 220px", fontSize: "12px" }}
          />
          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            disabled={busy}
            onClick={handleDirectiveSubmit}
          >
            {busy ? "Committing…" : "Apply Directive"}
          </button>
        </div>
        {wall1Violation && (
          <div role="alert" style={{ fontSize: "12px", color: "#D70015", fontWeight: 500 }}>
            {wall1Violation}
          </div>
        )}
      </div>
    </section>
  );
}

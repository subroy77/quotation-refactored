/**
 * Leaf Panel #10 — Demand Autonomy Tier, Nursery Stage & Emergency Kill-Switch Panel
 * (`web/src/screens/demand/panels/DemandAutonomyKillSwitchPanel.tsx`, `<= 260` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Enforces Wall 2 (`<= SUPERVISED_AUTOPILOT_T2`) & asymmetric step-up freshness
 * (`<= 3600s` engage emergency brake vs `<= 900s` release/tier/nursery mutations).
 */

import { useState } from "preact/hooks";
import type {
  DemandAutonomyKillSwitchStateDto,
  DemandKillSwitchActionKind,
  DemandKillSwitchAuditEventDto,
  NurseryRolloutStage,
  QuoteAutonomyTier,
} from "../../../types/demandGlassbox";

export interface DemandAutonomyKillSwitchPanelProps {
  readonly autonomyState: DemandAutonomyKillSwitchStateDto;
  readonly recentAuditEvents: readonly DemandKillSwitchAuditEventDto[];
  readonly auditChainValid: boolean;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly busy: boolean;
  readonly onRequestStepUpReauth: () => void;
  readonly onMutateKillSwitch: (draft: {
    readonly actionKind: DemandKillSwitchActionKind;
    readonly newAutonomyTier: QuoteAutonomyTier;
    readonly newNurseryStage: NurseryRolloutStage;
    readonly emergencyKillSwitchEngaged: boolean;
    readonly reasonText: string;
  }) => void;
}

export function DemandAutonomyKillSwitchPanel(props: DemandAutonomyKillSwitchPanelProps) {
  const {
    autonomyState,
    recentAuditEvents,
    auditChainValid,
    stepUpAuthAgeSeconds,
    busy,
    onRequestStepUpReauth,
    onMutateKillSwitch,
  } = props;

  const [selectedTier, setSelectedTier] = useState<QuoteAutonomyTier>(
    autonomyState.configured_autonomy_tier
  );
  const [selectedNursery, setSelectedNursery] = useState<NurseryRolloutStage>(
    autonomyState.nursery_rollout_stage
  );
  const [reasonText, setReasonText] = useState<string>("");

  const engageFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 3600;
  const strictFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 900;

  return (
    <section
      class="ap-card"
      data-testid="demand-autonomy-kill-switch-panel"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Demand Autonomy Tier, Nursery Stage &amp; Emergency Brake (Wall 2)
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Effective: <strong>{autonomyState.effective_autonomy_tier}</strong> · Nursery:{" "}
            <code>{autonomyState.nursery_rollout_stage}</code> · Audit Chain:{" "}
            <strong style={{ color: auditChainValid ? "#15803D" : "#D70015" }}>
              {auditChainValid ? "Ed25519 Verified" : "CHAIN ERROR"}
            </strong>
          </div>
        </div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={onRequestStepUpReauth}
        >
          {strictFresh
            ? `Step-Up Fresh (${stepUpAuthAgeSeconds}s)`
            : engageFresh
              ? `Engage-Only Fresh (${stepUpAuthAgeSeconds}s · Re-Auth for Release)`
              : "Step-Up Auth Required"}
        </button>
      </div>

      <div
        style={{
          padding: "10px 12px",
          borderRadius: "10px",
          background: autonomyState.emergency_kill_switch_engaged ? "#FEF2F2" : "#E8F8EE",
          border: `1px solid ${autonomyState.emergency_kill_switch_engaged ? "rgba(215,0,21,0.28)" : "rgba(22,163,74,0.24)"}`,
          color: autonomyState.emergency_kill_switch_engaged ? "#B91C1C" : "#15803D",
          fontSize: "12.5px",
          fontWeight: 600,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "10px",
          flexWrap: "wrap",
        }}
      >
        <span>
          {autonomyState.emergency_kill_switch_engaged
            ? `EMERGENCY BRAKE ENGAGED — ${autonomyState.kill_switch_reason}`
            : "Emergency Kill-Switch Disengaged · Supervised Human Issuance Enforced (Wall 2)"}
        </span>
        <button
          type="button"
          class={autonomyState.emergency_kill_switch_engaged ? "ap-btn ap-btn-primary ap-btn-sm" : "ap-btn ap-btn-danger-ghost ap-btn-sm"}
          disabled={busy}
          onClick={() =>
            onMutateKillSwitch({
              actionKind: autonomyState.emergency_kill_switch_engaged
                ? "KILL_SWITCH_RELEASED"
                : "KILL_SWITCH_ENGAGED",
              newAutonomyTier: autonomyState.emergency_kill_switch_engaged
                ? selectedTier
                : "MANUAL_ONLY_T0",
              newNurseryStage: selectedNursery,
              emergencyKillSwitchEngaged: !autonomyState.emergency_kill_switch_engaged,
              reasonText:
                reasonText.trim() ||
                (autonomyState.emergency_kill_switch_engaged
                  ? "Operator verified recovery and released Demand emergency brake."
                  : "Operator engaged Demand emergency brake to MANUAL_ONLY_T0."),
            })
          }
        >
          {autonomyState.emergency_kill_switch_engaged
            ? "Release Brake (<= 900s Step-Up)"
            : "Engage Emergency Brake (<= 3600s)"}
        </button>
      </div>

      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
        <select
          aria-label="Configured autonomy tier"
          class="ap-select"
          value={selectedTier}
          disabled={busy}
          onChange={(e) => setSelectedTier((e.target as HTMLSelectElement).value as QuoteAutonomyTier)}
        >
          <option value="MANUAL_ONLY_T0">MANUAL_ONLY_T0</option>
          <option value="ASSISTED_DRAFT_T1">ASSISTED_DRAFT_T1</option>
          <option value="SUPERVISED_AUTOPILOT_T2">SUPERVISED_AUTOPILOT_T2 (Wall 2 Max)</option>
        </select>
        <select
          aria-label="Nursery rollout stage"
          class="ap-select"
          value={selectedNursery}
          disabled={busy}
          onChange={(e) =>
            setSelectedNursery((e.target as HTMLSelectElement).value as NurseryRolloutStage)
          }
        >
          <option value="SHADOW_OBSERVATION_ONLY">SHADOW_OBSERVATION_ONLY</option>
          <option value="CANARY_ASSISTED_PILOT">CANARY_ASSISTED_PILOT</option>
          <option value="GRADUATED_CO_PILOT">GRADUATED_CO_PILOT</option>
        </select>
        <input
          type="text"
          class="ap-input"
          placeholder="Signed governance reason…"
          value={reasonText}
          disabled={busy}
          onInput={(e) => setReasonText((e.target as HTMLInputElement).value)}
          style={{ flex: "1 1 200px", fontSize: "12px" }}
        />
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy}
          onClick={() =>
            onMutateKillSwitch({
              actionKind:
                selectedTier !== autonomyState.configured_autonomy_tier
                  ? "AUTONOMY_TIER_CHANGED"
                  : "NURSERY_STAGE_CHANGED",
              newAutonomyTier: selectedTier,
              newNurseryStage: selectedNursery,
              emergencyKillSwitchEngaged: autonomyState.emergency_kill_switch_engaged,
              reasonText: reasonText.trim() || "Updated Demand autonomy tier / nursery rollout stage.",
            })
          }
        >
          Apply Policy ({"<= 900s"})
        </button>
      </div>

      {recentAuditEvents.length > 0 && (
        <div style={{ fontSize: "11.5px", color: "#6E6E73", display: "flex", flexDirection: "column", gap: "4px" }}>
          {recentAuditEvents.slice(0, 4).map((ev) => (
            <div key={ev.audit_event_id}>
              #{ev.audit_seq} <strong>{ev.action_kind}</strong> → {ev.new_autonomy_tier} / {ev.new_nursery_stage} ({ev.reason_text})
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/**
 * Screen 4 Additive Orchestrator — Demand Operations, FinOps Envelopes, Autonomy Kill-Switch,
 * QoS WFQ Policy & 120-Day Open-Validity Recall Radar
 * (`web/src/screens/demand/DemandControlRoomSection.tsx`, `<= 380` LOC — `D-06 § 4.3`).
 *
 * Mounted additively below the `6` preserved Supply Screen 4 cards in `WorkbenchScreens.tsx`
 * (`D-06 § 4.4`, `MIN-TRK-C-06`).
 */

import { useEffect, useState } from "preact/hooks";
import { ApiHttpError, extractApiErrorCode } from "../../api/client";
import {
  fetchDemandControlRoomOverview,
  postMutateDemandKillSwitch,
  putUpdateDemandFinOpsEnvelope,
  putUpdateDemandQosPolicy,
} from "../../api/demandGovernanceApi";
import { fetchDemandRecallRadar } from "../../api/demandRfqApi";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type { PersonaLensSelection } from "../../types/api";
import type {
  DemandControlRoomOverviewResponseDto,
  DemandFinOpsEnvelopeDto,
  DemandKillSwitchActionKind,
  DemandQosPolicyDto,
  NurseryRolloutStage,
  QuoteAutonomyTier,
  RecallRadarItemDto,
} from "../../types/demandGlassbox";
import { DemandAutonomyKillSwitchPanel } from "./panels/DemandAutonomyKillSwitchPanel";
import { DemandFinOpsBurnPanel } from "./panels/DemandFinOpsBurnPanel";
import { DemandQosAndModelSlotsPanel } from "./panels/DemandQosAndModelSlotsPanel";
import { DemandRecallRadarPanel } from "./panels/DemandRecallRadarPanel";

export interface DemandControlRoomSectionProps {
  readonly personaLens: PersonaLensSelection;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly onRequestStepUpReauth: () => void;
  readonly onOpenQuoteRevision: (quoteCaseUuid: string, revisionLabel: string) => void;
}

export function DemandControlRoomSection(props: DemandControlRoomSectionProps) {
  const { personaLens, stepUpAuthAgeSeconds, onRequestStepUpReauth, onOpenQuoteRevision } = props;

  const [overview, setOverview] = useState<DemandControlRoomOverviewResponseDto | null>(null);
  const [recallWindowDays, setRecallWindowDays] = useState<number>(120);
  const [recallItems, setRecallItems] = useState<readonly RecallRadarItemDto[]>([]);
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [stepUpBanner, setStepUpBanner] = useState<string | null>(null);

  function handleError(opName: string, err: unknown): void {
    reportUiDiagnosticError(opName, err);
    if (err instanceof ApiHttpError) {
      const code = extractApiErrorCode(err.detailPayload);
      if (err.status === 401 && (code === "STEP_UP_REAUTH_REQUIRED" || err.detail.includes("STEP_UP_REAUTH_REQUIRED"))) {
        setStepUpBanner(
          "Fresh Entra step-up authentication is required (<= 3600s to engage brake; <= 900s to release or mutate autonomy/FinOps/QoS)."
        );
        return;
      }
      if (err.status === 503 && code === "AUTH_REVOCATION_STORE_UNAVAILABLE") {
        setErrorMessage("Fail-closed 503: Auth revocation store unavailable. Control Room mutation aborted without retry.");
        return;
      }
    }
    setErrorMessage(err instanceof Error ? err.message : String(err));
  }

  async function refreshAll(): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    try {
      const [ctrlRes, recallRes] = await Promise.all([
        fetchDemandControlRoomOverview(personaLens, { recentAuditLimit: 20 }),
        fetchDemandRecallRadar(personaLens, { windowDays: 120 }),
      ]);
      if (ctrlRes.data) {
        setOverview(ctrlRes.data);
      }
      if (recallRes.data) {
        setRecallWindowDays(recallRes.data.window_days ?? 120);
        setRecallItems(recallRes.data.items);
      }
    } catch (err) {
      handleError("DemandControlRoom.refreshAll", err);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void refreshAll();
  }, [personaLens]);

  async function handleMutateKillSwitch(draft: {
    readonly actionKind: DemandKillSwitchActionKind;
    readonly newAutonomyTier: QuoteAutonomyTier;
    readonly newNurseryStage: NurseryRolloutStage;
    readonly emergencyKillSwitchEngaged: boolean;
    readonly reasonText: string;
  }): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const res = await postMutateDemandKillSwitch(personaLens, {
        action_kind: draft.actionKind,
        new_autonomy_tier: draft.newAutonomyTier,
        new_nursery_stage: draft.newNurseryStage,
        emergency_kill_switch_engaged: draft.emergencyKillSwitchEngaged,
        reason_text: draft.reasonText,
      });
      setStatusMessage(
        `Applied ${res.audit_event.action_kind} (Effective tier ${res.autonomy_state.effective_autonomy_tier} · Ed25519 #${res.audit_event.audit_seq}).`
      );
      await refreshAll();
    } catch (err) {
      handleError("DemandControlRoom.mutateKillSwitch", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateEnvelope(
    nextEnvelope: DemandFinOpsEnvelopeDto,
    reasonText: string
  ): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      await putUpdateDemandFinOpsEnvelope(personaLens, {
        envelope: nextEnvelope,
        reason_text: reasonText,
      });
      setStatusMessage("Updated Demand Wall-4 integer micro-INR FinOps envelope.");
      await refreshAll();
    } catch (err) {
      handleError("DemandControlRoom.updateEnvelope", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateQosPolicy(
    nextPolicy: DemandQosPolicyDto,
    reasonText: string
  ): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const res = await putUpdateDemandQosPolicy(personaLens, {
        qos_policy: nextPolicy,
        reason_text: reasonText,
      });
      setStatusMessage(
        `Saved Demand QoS WFQ policy (P0=${nextPolicy.p0_weight_bps ?? 0}, P1=${nextPolicy.p1_weight_bps ?? 0}, P2=${nextPolicy.p2_weight_bps ?? 0} bps · Ed25519 #${res.audit_event.audit_seq}).`
      );
      await refreshAll();
    } catch (err) {
      handleError("DemandControlRoom.updateQos", err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      data-testid="demand-control-room-section"
      style={{ display: "flex", flexDirection: "column", gap: "14px", marginTop: "18px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600, color: "#1D1D1F" }}>
            Demand-Side Operations, Wall-4 FinOps &amp; Autonomy Control Room
          </h2>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Unified Dual-Plane Control Room · Live Demand Plane isolated from Supply Compiler Plane
          </div>
        </div>
        <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={busy} onClick={() => void refreshAll()}>
          {busy ? "Refreshing…" : "Refresh Demand Telemetry"}
        </button>
      </div>

      {stepUpBanner && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FFFBEB", border: "1px solid #FDE68A", color: "#92400E", fontSize: "12.5px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <span>{stepUpBanner}</span>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onRequestStepUpReauth}>
            Step-Up Re-Auth Now
          </button>
        </div>
      )}

      {errorMessage && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid rgba(215,0,21,0.25)", color: "#B91C1C", fontSize: "12.5px" }}>
          {errorMessage}
        </div>
      )}

      {statusMessage && (
        <div style={{ padding: "10px 14px", borderRadius: "10px", background: "#E8F8EE", border: "1px solid rgba(22,163,74,0.24)", color: "#15803D", fontSize: "12.5px" }}>
          {statusMessage}
        </div>
      )}

      <DemandRecallRadarPanel
        windowDays={recallWindowDays}
        items={recallItems}
        onOpenQuoteRevision={onOpenQuoteRevision}
      />

      {overview ? (
        <>
          <DemandAutonomyKillSwitchPanel
            autonomyState={overview.autonomy_state}
            recentAuditEvents={overview.recent_kill_switch_audit_events}
            auditChainValid={overview.audit_chain_valid}
            stepUpAuthAgeSeconds={stepUpAuthAgeSeconds}
            busy={busy}
            onRequestStepUpReauth={onRequestStepUpReauth}
            onMutateKillSwitch={(draft) => void handleMutateKillSwitch(draft)}
          />

          <DemandFinOpsBurnPanel
            envelope={overview.finops_envelope}
            mtdDemandSettledMicroInr={overview.mtd_demand_settled_micro_inr}
            dailyDemandSettledMicroInr={overview.daily_demand_settled_micro_inr}
            mtdShadowSettledMicroInr={overview.mtd_shadow_settled_micro_inr}
            activeTrancheLeasedMicroInr={overview.active_tranche_leased_micro_inr}
            activeTrancheCount={overview.active_tranche_count}
            busy={busy}
            onUpdateEnvelope={(env, reason) => void handleUpdateEnvelope(env, reason)}
          />

          <DemandQosAndModelSlotsPanel
            qosPolicy={overview.autonomy_state.qos_policy}
            liveModelSlots={overview.live_model_slots}
            busy={busy}
            onUpdateQosPolicy={(pol, reason) => void handleUpdateQosPolicy(pol, reason)}
          />
        </>
      ) : (
        <div class="ap-card" style={{ padding: "16px 18px", fontSize: "12.5px", color: "#6E6E73" }}>
          {busy ? "Loading Demand Control Room telemetry…" : "Sign in with Ops/FinOps role to inspect Demand Control Room telemetry."}
        </div>
      )}
    </section>
  );
}

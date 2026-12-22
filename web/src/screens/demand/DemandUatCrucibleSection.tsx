/**
 * Screen 3 (Tab B) Orchestrator — Airlocked UAT Constructive Crucible,
 * DEV-55 Two-Person Safety Exception Adjudication & Pure-Integer PAVA Calibration
 * (`web/src/screens/demand/DemandUatCrucibleSection.tsx`, `<= 380` LOC — `D-06 § 4.3`).
 */

import { useEffect, useState } from "preact/hooks";
import { ApiHttpError, extractApiErrorCode } from "../../api/client";
import {
  fetchDemandCalibrationMaps,
  fetchDemandUatRuns,
  fetchDev55SafetyOverlays,
  postAdjudicateDev55OverlayProposal,
  postEnqueueDemandUatRun,
  postFitCalibrationMap,
  postProposeDev55Overlay,
  type Dev55OverlayProposalDto,
} from "../../api/demandGovernanceApi";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type { PersonaLensSelection } from "../../types/api";
import type {
  CalibrationCohortProvenanceKind,
  DemandUatAggregateScorecardDto,
  DemandUatEvaluationRequestDto,
  DemandUatRunScope,
  Dev55SafetyExceptionOverlayDto,
  ExactBpsIsotonicCalibrationMapDto,
  SafetyExceptionClass,
} from "../../types/demandGlassbox";
import { RING0_CALIBRATION_THRESHOLDS_BPS } from "../../types/demandGlassbox";
import { PavaCalibrationPanel } from "./panels/PavaCalibrationPanel";
import { SafetyExceptionAdjudicationDrawer } from "./panels/SafetyExceptionAdjudicationDrawer";
import { UatScorecardPanel } from "./panels/UatScorecardPanel";

export interface DemandUatCrucibleSectionProps {
  readonly personaLens: PersonaLensSelection;
  readonly currentActorOid: string;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly onRequestStepUpReauth: () => void;
}

export function DemandUatCrucibleSection(props: DemandUatCrucibleSectionProps) {
  const { personaLens, currentActorOid, stepUpAuthAgeSeconds, onRequestStepUpReauth } = props;

  const [requests, setRequests] = useState<readonly DemandUatEvaluationRequestDto[]>([]);
  const [scorecards, setScorecards] = useState<readonly DemandUatAggregateScorecardDto[]>([]);
  const [overlays, setOverlays] = useState<readonly Dev55SafetyExceptionOverlayDto[]>([]);
  const [pendingProposals, setPendingProposals] = useState<readonly Dev55OverlayProposalDto[]>([]);
  const [overlayBundleSha256, setOverlayBundleSha256] = useState<string>("");
  const [calibrationMaps, setCalibrationMaps] = useState<readonly ExactBpsIsotonicCalibrationMapDto[]>([]);
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [stepUpBanner, setStepUpBanner] = useState<string | null>(null);

  async function refreshAll(): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    try {
      const [runsRes, overlaysRes, mapsRes] = await Promise.all([
        fetchDemandUatRuns(personaLens, { limit: 40 }),
        fetchDev55SafetyOverlays(personaLens),
        fetchDemandCalibrationMaps(personaLens),
      ]);
      if (runsRes.data) {
        setRequests(runsRes.data.requests);
        setScorecards(runsRes.data.scorecards);
      }
      if (overlaysRes.data) {
        setOverlays(overlaysRes.data.overlays);
        setOverlayBundleSha256(overlaysRes.data.overlay_bundle_sha256);
      }
      if (mapsRes.data) {
        setCalibrationMaps(mapsRes.data.calibration_maps);
      }
    } catch (err) {
      handleError("DemandUatCrucible.refreshAll", err);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void refreshAll();
  }, [personaLens]);

  function handleError(opName: string, err: unknown): void {
    reportUiDiagnosticError(opName, err);
    if (err instanceof ApiHttpError) {
      const code = extractApiErrorCode(err.detailPayload);
      if (err.status === 401 && (code === "STEP_UP_REAUTH_REQUIRED" || err.detail.includes("STEP_UP_REAUTH_REQUIRED"))) {
        setStepUpBanner(
          "Fresh Entra step-up authentication (<= 900s) is required for UAT release gate, overlay ratification, or PAVA fit."
        );
        return;
      }
      if (err.status === 503 && code === "AUTH_REVOCATION_STORE_UNAVAILABLE") {
        setErrorMessage("Fail-closed 503: Auth revocation store unavailable. Mutation blocked without retry.");
        return;
      }
    }
    setErrorMessage(err instanceof Error ? err.message : String(err));
  }

  async function handleEnqueueUatRun(
    runScope: DemandUatRunScope,
    cartridgeEpochSha256: string,
    calibrationMapSha256: string,
    bundleSha256: string
  ): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const queued = await postEnqueueDemandUatRun(personaLens, {
        run_scope: runScope,
        cartridge_epoch_sha256: cartridgeEpochSha256.trim(),
        calibration_map_sha256: calibrationMapSha256.trim(),
        overlay_bundle_sha256: (bundleSha256.trim() || overlayBundleSha256).trim(),
      });
      setStatusMessage(
        `Enqueued airlocked ${queued.run_scope} evaluation (Request ${queued.request_id.slice(0, 8)} · ${queued.status}).`
      );
      await refreshAll();
    } catch (err) {
      handleError("DemandUatCrucible.enqueueRun", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeOverlay(draft: {
    readonly caseId: string;
    readonly itemTagOrSlotKey: string;
    readonly exceptionClass: SafetyExceptionClass;
    readonly historicalOfferDefectSummary: string;
    readonly expectedSafeSystemVerdict: string;
    readonly buyerClauseEvidenceSha256: string;
    readonly buyerClauseEvidenceBlobUri?: string | null;
    readonly supersedesOverlayId: string | null;
  }): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const proposal = await postProposeDev55Overlay(personaLens, {
        case_id: draft.caseId,
        item_tag_or_slot_key: draft.itemTagOrSlotKey,
        exception_class: draft.exceptionClass,
        historical_offer_defect_summary: draft.historicalOfferDefectSummary,
        expected_safe_system_verdict: draft.expectedSafeSystemVerdict,
        buyer_clause_evidence_sha256: draft.buyerClauseEvidenceSha256,
        buyer_clause_evidence_blob_uri: draft.buyerClauseEvidenceBlobUri ?? null,
        supersedes_overlay_id: draft.supersedesOverlayId,
      });
      setPendingProposals((prev) => [proposal, ...prev]);
      setStatusMessage(
        `Proposed DEV_55 overlay ${proposal.proposal_id.slice(0, 8)} for ${proposal.case_id} — awaiting distinct Safety Approver countersign.`
      );
      await refreshAll();
    } catch (err) {
      handleError("DemandUatCrucible.proposeOverlay", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleAdjudicateProposal(
    proposalId: string,
    decision: "RATIFY_ACTIVE" | "REJECT"
  ): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    try {
      const res = await postAdjudicateDev55OverlayProposal(personaLens, proposalId, {
        decision,
        adjudication_note:
          decision === "RATIFY_ACTIVE"
            ? "Peer Safety Approver verified evidence and ratified overlay."
            : "Returned by peer reviewer.",
      });
      setPendingProposals((prev) => prev.filter((p) => p.proposal_id !== proposalId));
      setStatusMessage(`DEV_55 proposal ${proposalId.slice(0, 8)} resolved as ${res.status}.`);
      await refreshAll();
    } catch (err) {
      handleError("DemandUatCrucible.adjudicateProposal", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleTriggerPavaFit(
    modelSlotName: string,
    modelWeightEpoch: string,
    cohortProvenanceKind: CalibrationCohortProvenanceKind
  ): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const fitted = await postFitCalibrationMap(personaLens, {
        model_slot_name: modelSlotName.trim(),
        model_weight_epoch: modelWeightEpoch.trim(),
        cohort_provenance_kind: cohortProvenanceKind,
      });
      setStatusMessage(
        `Fitted PAVA calibration map ${fitted.calibration_map_sha256.slice(0, 12)}… (ECE ${fitted.ece_pre_bps} → ${fitted.ece_post_bps} bps).`
      );
      await refreshAll();
    } catch (err) {
      handleError("DemandUatCrucible.fitPava", err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div data-testid="demand-uat-crucible-section" style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
          Airlocked UAT Crucible · Pure-Integer PAVA Calibration · Two-Person DEV-55 Safety Overlays
        </div>
        <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={busy} onClick={() => void refreshAll()}>
          {busy ? "Refreshing…" : "Refresh UAT & Calibration"}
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

      <UatScorecardPanel
        requests={requests}
        scorecards={scorecards}
        stepUpAuthAgeSeconds={stepUpAuthAgeSeconds}
        busy={busy}
        onRequestStepUpReauth={onRequestStepUpReauth}
        onEnqueueUatRun={(scope, cartSha, calSha, ovSha) =>
          void handleEnqueueUatRun(scope, cartSha, calSha, ovSha)
        }
      />

      <SafetyExceptionAdjudicationDrawer
        overlays={overlays}
        pendingProposals={pendingProposals}
        overlayBundleSha256={overlayBundleSha256}
        currentActorOid={currentActorOid}
        stepUpAuthAgeSeconds={stepUpAuthAgeSeconds}
        busy={busy}
        onRequestStepUpReauth={onRequestStepUpReauth}
        onProposeOverlay={(draft) => void handleProposeOverlay(draft)}
        onAdjudicateProposal={(pid, dec) => void handleAdjudicateProposal(pid, dec)}
      />

      <PavaCalibrationPanel
        calibrationMaps={calibrationMaps}
        ring0ThresholdsBps={RING0_CALIBRATION_THRESHOLDS_BPS}
        stepUpAuthAgeSeconds={stepUpAuthAgeSeconds}
        busy={busy}
        onRequestStepUpReauth={onRequestStepUpReauth}
        onTriggerPavaFit={(slot, epoch, prov) => void handleTriggerPavaFit(slot, epoch, prov)}
      />
    </div>
  );
}

/**
 * Screen 2 Orchestrator — Glassbox Quotation Co-Pilot, Dual-Pane Shared 3-Bitmap Canvas
 * & 409 OCC Disjoint-Rebase State Machine (`web/src/screens/demand/QuotationCopilotWorkspace.tsx`, `<= 450` LOC).
 *
 * Hosts migrated `LM-SPA-01` `data-testid="screen2-quote-sandbox"` (`D-06 § 4.4`) and
 * allocates ONE `SharedPageBitmapLruPool(3)` (~105 MB VRAM cap) shared across Left
 * (`DEMAND_BUYER_RFQ`) and Right (`SUPPLY_CATALOG_BROCHURE`) `BpsCanvasViewport` panes (`D-06 § 4.2`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import { makeClientUuidV4 } from "../../utils/clientUuid";
import { ApiHttpError, fetchArtifactOpticalManifest } from "../../api/client";
import {
  fetchDemandArtifactPagesManifest,
  fetchDemandArtifactSinglePageAnchors,
  fetchDemandCachedPagePngWithEtag,
  fetchDemandTurnGlassbox,
  postSubmitDemandCopilotTurn,
} from "../../api/demandRfqApi";
import { BpsCanvasViewport, createSharedPageBitmapLruPool } from "../../components/BpsCanvasViewport";
import type { DecodedPageDrawable, SharedPageBitmapLruPool } from "../../components/BpsCanvasViewport";
import { ConfigurationAndPhysicsWorkbench } from "../../components/ConfigurationAndPhysicsWorkbench";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type { ArtifactOpticalManifestDto, PersonaLensSelection, SpotlightTargetDto } from "../../types/api";
import type {
  CompositeVersionVectorDto,
  CopilotPaceMode,
  EngineerTurnActionRequestDto,
  GlassboxReadResponseDto,
  OccRebaseState,
  OccTurnConflictDetailDto,
  OverridePromotionScope,
  OverrideReSolveRequestDto,
  QuoteOverrideReasonKind,
  SpatialEvidenceCitationDto,
  SteeringCommandKind,
} from "../../types/demandGlassbox";
import { DemandProgressPoller } from "./DemandProgressPoller";
import { ActionQueueAndBlindSpotPanel } from "./panels/ActionQueueAndBlindSpotPanel";
import { ReasoningGraphExplorerPanel } from "./panels/ReasoningGraphExplorerPanel";
import { SpecGroupConfigAndOverrideDrawer } from "./panels/SpecGroupConfigAndOverrideDrawer";
import { TurnNarrativeAndSteeringPanel } from "./panels/TurnNarrativeAndSteeringPanel";

export function evaluateOccTurnConflict(
  state: OccRebaseState,
  conflict: OccTurnConflictDetailDto,
  options: { readonly isSafetyCriticalOrIssuance: boolean }
): OccRebaseState {
  const canAutoRebase =
    conflict.conflict_code === "OCC_TURN_CONFLICT" &&
    conflict.disjoint_rebase_eligible &&
    conflict.conflicting_spec_group_ids.length === 0 &&
    !options.isSafetyCriticalOrIssuance &&
    state.rebaseAttempts < 1;

  return {
    ...state,
    phase: canAutoRebase ? "AUTO_REBASE_READY" : "MANUAL_DIFF_REQUIRED",
    vLive: conflict.server_v_live,
    turnSeq: conflict.server_turn_seq,
    preemptionEpoch: conflict.server_preemption_epoch,
    committedWalLsn: conflict.server_wal_lsn ?? state.committedWalLsn,
    rebaseAttempts: canAutoRebase ? state.rebaseAttempts + 1 : state.rebaseAttempts,
    activeConflict: conflict,
  };
}

const DEFAULT_V_LIVE: CompositeVersionVectorDto = {
  v_intake: 0,
  v_compliance: 0,
  v_bom: 0,
  v_sourcing: 0,
  v_pricing: 0,
  v_terms: 0,
  v_proposal: 0,
};

function isOccConflictPayload(payload: unknown): payload is OccTurnConflictDetailDto {
  if (typeof payload !== "object" || payload === null) return false;
  const rec = payload as Record<string, unknown>;
  return typeof rec.conflict_code === "string" && typeof rec.server_turn_seq === "number";
}

export interface QuotationCopilotWorkspaceProps {
  readonly personaLens: PersonaLensSelection;
  readonly caseUuid: string | null;
  readonly revisionLabel: string;
  readonly canSubmitFeedback: boolean;
  readonly onNavigateToEnquiries: () => void;
  readonly onNavigateToReleaseGate: () => void;
}

export function QuotationCopilotWorkspace(props: QuotationCopilotWorkspaceProps) {
  const { personaLens, caseUuid, revisionLabel, canSubmitFeedback, onNavigateToEnquiries, onNavigateToReleaseGate } = props;

  // Single shared 3-bitmap (~105 MB) LRU GPU pool across Left Buyer RFQ & Right Catalog Brochure panes
  const sharedBitmapPoolRef = useRef<SharedPageBitmapLruPool<DecodedPageDrawable> | null>(null);
  if (sharedBitmapPoolRef.current === null) {
    sharedBitmapPoolRef.current = createSharedPageBitmapLruPool<DecodedPageDrawable>(3);
  }

  const [glassbox, setGlassbox] = useState<GlassboxReadResponseDto | null>(null);
  const [paceMode, setPaceMode] = useState<CopilotPaceMode>("GUIDED_COPILOT");
  const [occState, setOccState] = useState<OccRebaseState>({
    phase: "SYNCHRONIZED",
    strongEtag: '"v:0.0.0.0.0.0.0:t:0"',
    vLive: DEFAULT_V_LIVE,
    turnSeq: 0,
    preemptionEpoch: 1,
    committedWalLsn: "0/0",
    rebaseAttempts: 0,
    activeConflict: null,
  });
  const [pendingRetryPayload, setPendingRetryPayload] = useState<EngineerTurnActionRequestDto | OverrideReSolveRequestDto | null>(null);
  const [showRawJson, setShowRawJson] = useState<boolean>(false);
  const [showSandboxDrawer, setShowSandboxDrawer] = useState<boolean>(false);
  const [buyerManifest, setBuyerManifest] = useState<ArtifactOpticalManifestDto | null>(null);
  const [catalogManifest, setCatalogManifest] = useState<ArtifactOpticalManifestDto | null>(null);
  const [buyerFocus, setBuyerFocus] = useState<SpotlightTargetDto | null>(null);
  const [catalogFocus, setCatalogFocus] = useState<SpotlightTargetDto | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // The case, revision and lens on screen now. A response for an earlier selection is ignored,
  // so one revision's state is never shown under another.
  const glassboxScopeKey = `${personaLens}|${caseUuid ?? ""}|${revisionLabel}`;
  const glassboxScopeKeyRef = useRef(glassboxScopeKey);
  glassboxScopeKeyRef.current = glassboxScopeKey;

  async function loadGlassbox(minWalLsn?: string | null): Promise<GlassboxReadResponseDto | null> {
    if (!caseUuid) return null;
    const requestScopeKey = glassboxScopeKey;
    try {
      const res = await fetchDemandTurnGlassbox(personaLens, caseUuid, revisionLabel, { minWalLsn: minWalLsn ?? undefined });
      if (glassboxScopeKeyRef.current !== requestScopeKey) {
        return null;
      }
      if (res.data) {
        const gb = res.data;
        setGlassbox(gb);
        setPaceMode(gb.pace_mode);
        setOccState((prev) => ({
          ...prev,
          phase: "SYNCHRONIZED",
          strongEtag: gb.strong_etag,
          vLive: gb.envelope?.v_live ?? prev.vLive,
          turnSeq: gb.envelope?.turn_seq ?? prev.turnSeq,
          preemptionEpoch: gb.preemption_epoch,
          committedWalLsn: gb.committed_wal_lsn,
          activeConflict: null,
        }));
        return gb;
      }
    } catch (err: unknown) {
      if (glassboxScopeKeyRef.current !== requestScopeKey) {
        return null;
      }
      setErrorMsg(reportUiDiagnosticError("fetchDemandTurnGlassbox", err));
    }
    return null;
  }

  useEffect(() => {
    void loadGlassbox(null);
  }, [personaLens, caseUuid, revisionLabel]);

  async function submitTurnWithOcc(
    payload: EngineerTurnActionRequestDto | OverrideReSolveRequestDto,
    isSafetyCritical: boolean,
    overrideEtag?: string,
    autoRebaseAttempts = 0
  ): Promise<void> {
    if (!caseUuid) return;
    setBusy(true);
    setErrorMsg(null);
    setOccState((prev) => ({ ...prev, phase: "SUBMITTING_TURN" }));
    try {
      const res = await postSubmitDemandCopilotTurn(personaLens, caseUuid, revisionLabel, overrideEtag ?? occState.strongEtag, payload);
      if (res.data) {
        const lsn = res.data.committed_wal_lsn ?? occState.committedWalLsn;
        setPendingRetryPayload(null);
        setOccState((prev) => ({
          ...prev,
          phase: "SYNCHRONIZED",
          strongEtag: res.data?.strong_etag ?? prev.strongEtag,
          vLive: res.data?.v_live ?? prev.vLive,
          turnSeq: res.data?.committed_turn_seq ?? prev.turnSeq,
          committedWalLsn: lsn,
          rebaseAttempts: 0,
          activeConflict: null,
        }));
        await loadGlassbox(lsn);
      }
    } catch (err: unknown) {
      if (err instanceof ApiHttpError && err.status === 409 && isOccConflictPayload(err.detailPayload)) {
        // `occState` here is the value from the render that started the first attempt, so the
        // number of automatic rebases already made is carried in the call, not read from it.
        const nextOcc = evaluateOccTurnConflict(
          { ...occState, rebaseAttempts: autoRebaseAttempts },
          err.detailPayload,
          { isSafetyCriticalOrIssuance: isSafetyCritical }
        );
        setOccState(nextOcc);
        setPendingRetryPayload(payload);
        if (nextOcc.phase === "AUTO_REBASE_READY") {
          const refreshed = await loadGlassbox(nextOcc.committedWalLsn);
          if (refreshed) {
            await submitTurnWithOcc(
              { ...payload, expected_preemption_epoch: refreshed.preemption_epoch },
              isSafetyCritical,
              refreshed.strong_etag,
              autoRebaseAttempts + 1
            );
            return;
          }
        }
      } else {
        setErrorMsg(reportUiDiagnosticError("postSubmitDemandCopilotTurn", err));
        setOccState((prev) => ({ ...prev, phase: "SYNCHRONIZED" }));
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleJumpToCitation(cit: SpatialEvidenceCitationDto): Promise<void> {
    if (!caseUuid) return;
    const p = cit.bbox_bps.poly8_bps;
    const target: SpotlightTargetDto = {
      unit_index: cit.page_number,
      anchor_id: "",
      sub_span_ref: cit.verbatim_excerpt.slice(0, 64),
      bbox_bps: {
        x0_bps: cit.bbox_bps.x0_bps,
        y0_bps: cit.bbox_bps.y0_bps,
        x1_bps: cit.bbox_bps.x1_bps,
        y1_bps: cit.bbox_bps.y1_bps,
        poly8_bps: p ? [p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7]] : null,
      },
    };
    try {
      if (cit.source_kind === "BUYER_ARTIFACT") {
        const res = await fetchDemandArtifactPagesManifest(personaLens, caseUuid, revisionLabel, cit.document_id, { focusPage: cit.page_number });
        if (res.data) {
          setBuyerManifest(res.data);
          setBuyerFocus(target);
        }
      } else {
        const man = await fetchArtifactOpticalManifest(personaLens, cit.document_id, { focusPage: cit.page_number });
        setCatalogManifest(man);
        setCatalogFocus(target);
      }
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("jumpToSpatialCitation", err));
    }
  }

  function submitEngineerAction(patch: Partial<EngineerTurnActionRequestDto>, keyPrefix: string): void {
    void submitTurnWithOcc(
      {
        command_type: "ENGINEER_TURN_ACTION",
        action_id: makeClientUuidV4(),
        idempotency_key: `${keyPrefix}-${Date.now()}`,
        expected_preemption_epoch: occState.preemptionEpoch,
        engineer_note: "",
        promote_to_buyer_rfi: false,
        target_spec_group_ids: [],
        ...patch,
      },
      false
    );
  }

  if (!caseUuid) {
    return (
      <section class="ap-card" data-testid="screen2-quote-sandbox" style={{ padding: "22px", display: "flex", flexDirection: "column", gap: "10px" }}>
        <strong style={{ fontSize: "15px" }}>Select or Create an Enquiry Case to Open the Co-Pilot Cockpit</strong>
        <div>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onNavigateToEnquiries}>
            Go to Enquiries (Screen 1)
          </button>
        </div>
      </section>
    );
  }

  const envelope = glassbox?.envelope ?? null;

  return (
    <div data-testid="screen2-quote-sandbox" style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div style={{ fontSize: "13px", color: "#424245" }}>
          Case <code>{caseUuid.slice(0, 8)}…</code> · Rev <code>{revisionLabel}</code> · Stage <code>{glassbox?.lifecycle_stage ?? "LOADING"}</code>
        </div>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setShowSandboxDrawer((v) => !v)}>
            {showSandboxDrawer ? "Hide Reference Sandbox" : "Open Reference Sandbox (5C)"}
          </button>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onNavigateToReleaseGate}>
            Proceed to Proposal Release (Screen 3)
          </button>
        </div>
      </div>

      <DemandProgressPoller
        personaLens={personaLens}
        caseUuid={caseUuid}
        revisionLabel={revisionLabel}
        onProgressAdvanced={(snap) => {
          if (snap.quiescent) void loadGlassbox(occState.committedWalLsn);
        }}
      />

      {errorMsg && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12.5px" }}>
          {errorMsg}
        </div>
      )}

      {envelope && (
        <>
          <TurnNarrativeAndSteeringPanel
            envelope={envelope}
            paceMode={paceMode}
            activeConflict={occState.activeConflict}
            busy={busy}
            onSelectPaceMode={(nextMode) => {
              setPaceMode(nextMode);
              submitEngineerAction({ directive_kind: "SET_PACE_MODE", target_spec_group_ids: [], engineer_note: `Set pace mode ${nextMode}` }, "pace");
            }}
            onJumpToEvidence={(cit) => void handleJumpToCitation(cit)}
            onToggleAttributionExclusion={(sourceRecordId, exclude) =>
              submitEngineerAction({ directive_kind: "EXCLUDE_PRECEDENT_FOR_ENQUIRY", excluded_attribution_id: exclude ? sourceRecordId : null }, "attr")
            }
            onSubmitSteeringDirective={(kind: SteeringCommandKind, ids, note) =>
              submitEngineerAction({ directive_kind: kind, target_spec_group_ids: [...ids], engineer_note: note }, "steer")
            }
            onResolveOccConflict={(strategy) => {
              if (strategy === "ACCEPT_SERVER") {
                setPendingRetryPayload(null);
                void loadGlassbox(occState.committedWalLsn);
              } else if (pendingRetryPayload) {
                void loadGlassbox(occState.committedWalLsn).then((gb) => {
                  if (gb) void submitTurnWithOcc({ ...pendingRetryPayload, expected_preemption_epoch: gb.preemption_epoch }, true, gb.strong_etag);
                });
              }
            }}
          />

          <ActionQueueAndBlindSpotPanel
            assistCards={envelope.prioritized_human_actions}
            blindSpots={envelope.blind_spot_radar}
            busy={busy}
            onResolveAssistCard={(promptId, selectedChoice, note) =>
              submitEngineerAction({ target_assist_prompt_id: promptId, selected_choice_value: selectedChoice, engineer_note: note }, `assist-${promptId.slice(0, 8)}`)
            }
            onPromoteToBuyerRfi={(promptId, note) =>
              submitEngineerAction({ target_assist_prompt_id: promptId, promote_to_buyer_rfi: true, engineer_note: note }, `rfi-${promptId.slice(0, 8)}`)
            }
            onJumpToCitation={(cit) => void handleJumpToCitation(cit)}
          />

          <ReasoningGraphExplorerPanel
            citations={envelope.causal_citations}
            physicsProofs={envelope.physics_proofs}
            appliedFeedback={envelope.applied_feedback_learnings}
            showRawReceiptJson={showRawJson}
            onToggleRawReceiptJson={() => setShowRawJson((v) => !v)}
            onInspectCitation={(cit) => void handleJumpToCitation(cit)}
          />
        </>
      )}

      <SpecGroupConfigAndOverrideDrawer
        quoteCaseUuid={caseUuid}
        revisionLabel={revisionLabel}
        vLive={occState.vLive}
        selectedSpecGroupId={null}
        busy={busy}
        onSubmitSlotOverride={(draft: {
          readonly specGroupId: string;
          readonly slotId: string;
          readonly overrideValue: string;
          readonly reasonChip: QuoteOverrideReasonKind;
          readonly promotionScope: OverridePromotionScope | null;
          readonly justificationNote: string;
        }) =>
          void submitTurnWithOcc(
            {
              command_type: "OVERRIDE_RESOLVE",
              idempotency_key: `ovr-${draft.specGroupId}-${Date.now()}`,
              expected_preemption_epoch: occState.preemptionEpoch,
              spec_group_id: draft.specGroupId,
              slot_id: draft.slotId,
              override_value: draft.overrideValue,
              reason_chip: draft.reasonChip,
              promotion_scope: draft.promotionScope,
              justification_note: draft.justificationNote,
            },
            true
          )
        }
      />

      {(buyerManifest || catalogManifest) && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(460px, 1fr))", gap: "12px", minHeight: "540px" }}>
          {buyerManifest && (
            <div style={{ height: "560px", borderRadius: "12px", overflow: "hidden", border: "1px solid var(--ap-border)" }}>
              <BpsCanvasViewport
                manifest={buyerManifest}
                personaLens={personaLens}
                focusTarget={buyerFocus}
                surfaceKind="DEMAND_BUYER_RFQ"
                sharedBitmapPool={sharedBitmapPoolRef.current}
                paneTitleOverride={`Buyer RFQ · ${buyerManifest.original_filename}`}
                fetchPagePngFn={fetchDemandCachedPagePngWithEtag}
                fetchPageAnchorsFn={(lens, artId, pageNo, opts) =>
                  fetchDemandArtifactSinglePageAnchors(lens, caseUuid, revisionLabel, artId, pageNo, opts)
                }
                onConfirmAmberSelectionMark={(markId, state) =>
                  submitEngineerAction({ amber_selection_mark_id: markId, amber_selection_state: state }, `amber-${markId}`)
                }
                onCloseStudio={() => setBuyerManifest(null)}
              />
            </div>
          )}
          {catalogManifest && (
            <div style={{ height: "560px", borderRadius: "12px", overflow: "hidden", border: "1px solid var(--ap-border)" }}>
              <BpsCanvasViewport
                manifest={catalogManifest}
                personaLens={personaLens}
                focusTarget={catalogFocus}
                surfaceKind="SUPPLY_CATALOG_BROCHURE"
                sharedBitmapPool={sharedBitmapPoolRef.current}
                paneTitleOverride={`Catalog Proof · ${catalogManifest.original_filename}`}
                onCloseStudio={() => setCatalogManifest(null)}
              />
            </div>
          )}
        </div>
      )}

      {showSandboxDrawer && (
        <ConfigurationAndPhysicsWorkbench personaLens={personaLens} surfaceMode="SCREEN_2_EMBED" canSubmitFeedback={canSubmitFeedback} />
      )}
    </div>
  );
}

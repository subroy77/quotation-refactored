/**
 * Unified `Screen 5B` Domain Compiler, Rolling `build_id` & Stationery Shell
 * (`web/src/screens/Screen5SupplyStudio/Screen5BCompilerShell.tsx` — `CA-09.5` / `F3=A`).
 *
 * Hosts props-pure panels under `Screen5SupplyStudio/panels/` (`FamilyOntologyExplorerPanel` +
 * `StationeryStudioPanel` + locked `#10`/`#11` Safety & Release status pills) plus `94vh`
 * Apple Quick Look `BpsCanvasViewport` `[bbox]` PDF source jumping (`0` client storage, `0` raw HTML).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  ApiHttpError,
  extractApiErrorCode,
  fetchArtifactOpticalManifest,
  fetchCompiledFamilyDetail,
  fetchCompilerConflictTickets,
  fetchCompilerDiagnosticProposals,
  fetchCompilerFamiliesOverview,
  fetchEpochReleaseOverview,
  fetchFamilyCausalProofDag,
  fetchGuildStudioOverview,
  fetchOverlayRebaseReceipts,
  fetchPrecedentsInboxOverview,
  fetchPreferencesStudioOverview,
  fetchRecallBlastRadiusPreview,
  fetchSafetyStudioOverview,
  fetchSupplyArtifactsInventory,
  notifyEpochUpdated,
  postAcceptDiagnosticProposal,
  postAskSupplyAdvisory,
  postConfirmCrossSliceJoin,
  postCosignFamilySafetyEnvelope,
  postCosignSafetyApprover,
  postDecodeFamilyModelCode,
  postDryRunCrossSliceJoin,
  postEmergencySafetyHotfixFork,
  postEnqueueFamilyGuildReanalysis,
  postEvaluateFamilyOemDuty,
  postEvaluatePreferencesWhatIf,
  postEvaluateSafetyWhatIf,
  postExecuteCrossSliceJoinRevoke,
  postPinHydrotestDivisor,
  postPromoteCanaryEpoch,
  postPromotePrecedentBackfillEpoch,
  postProposeCrossSliceJoin,
  postQuarantineGraphicHolds,
  postRatifySafetyPacks,
  postRebaseShiftedAnchors,
  postResolveBrochureGapTicket,
  postResolveSafetyConflict,
  postResolveStewardGrammarConflict,
  postReviewDialectCandidate,
  postRevokeCrossSliceJoin,
  postRunAirlockedCanary,
  postRunDev55PrecedentMiner,
  postRunSupplyCompiler,
  postSealBaselineEpoch,
  postSimulateCadAndPadTiler,
  postToggleFamilyHoldback,
  postUpdateMaterialCostTier,
  postUpdateSlotOptionPreference,
  postUpsertStatutoryCertificate,
  postVerifyCandidateBuild,
  fetchSupplyStudioGovernanceOverview,
  postCopilotDraftRulePills,
  postCountersignPendingSafetyOverlay,
  postPromoteFieldNomination,
  postSealThreeLaneEpoch,
  postStageStewardRuleOverlay,
  fetchSupplyClosureOverview,
  postWarmRingRollback,
} from "../../api/client";
import {
  fetchAvailableVerticalPacks,
  fetchSupplyGovernanceProposals,
  fetchVerticalPackBindings,
  postBindVerticalPackDualKey,
  postCountersignSupplyGovernanceProposal,
  postMutateSupplyEmergencyBrake,
  postRegisterVerifiedFormulaExpression,
  postUpsertScenarioSkillPlaybook,
} from "../../api/closureApi";
import {
  defaultStationeryStudioApiActions,
  fetchNormativePackDrafts,
  fetchNormativeStudioAvailablePacks,
  postImportNormativeReferenceSheet,
  postProveAndStageNormativePackDraft,
  postSealNormativePackDraft,
} from "../../api/studioApi";
import { isStepUpAuthStale } from "../../auth/pkceOidcClient";
import { AlertIcon, CheckCircleIcon, RefreshIcon } from "../../components/AppleIcons";
import {
  BpsCanvasViewport,
  createSharedPageBitmapLruPool,
  type DecodedPageDrawable,
  type SharedPageBitmapLruPool,
} from "../../components/BpsCanvasViewport";
import { GlossaryModal } from "../../components/GlossaryTerm";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type {
  ArtifactOpticalManifestDto,
  AvailableVerticalPackDescriptorDto,
  CadAndPadSimulationDto,
  CatalogStudioStageReadinessDto,
  CompiledFamilyExplorerCardDto,
  CompiledFamilyExplorerDetailDto,
  CompilerDiagnosticProposalDto,
  CorpusMorphologyArchetypeCode,
  CrossSliceJoinDryRunResultDto,
  EmergencyHotfixForkReceiptDto,
  EpochReleaseOverviewDto,
  EpochSealReceiptDto,
  FamilyCausalProofDagDto,
  GuildStudioOverviewDto,
  NormativePackDraftDto,
  NormativeSymbolicProofReceiptDto,
  OccRebaseConflictSnapshot,
  OverlayRebaseReceiptViewDto,
  PersonaLensSelection,
  PrecedentInboxOverviewDto,
  PreferencesStudioOverviewDto,
  RecallBlastRadiusReportViewDto,
  ReconciliationConflictTicketDto,
  RollingBuildWorkspaceSummaryDto,
  SafetyStudioOverviewDto,
  SpatialProvenanceRefDto,
  SpotlightTargetDto,
  SupplyAdvisoryResponseDto,
  SupplyClosureOverviewDto,
  SupplyGovernanceProposalDto,
  SupplyStudioGovernanceOverviewDto,
  VerticalPackBindingDto,
  WorkbenchScreenId,
} from "../../types/api";
import type { OperationsSectionId } from "../control_plane/ControlPlaneOperationsView";
import { StepUpVerifySheet } from "../control_plane/StepUpVerifySheet";
import { CadSimulatorSubPanel } from "./panels/CadSimulatorSubPanel";
import { ClusterDClosureAndWarmRingPanel } from "./panels/ClusterDClosureAndWarmRingPanel";
import { CrossSliceJoinLifecyclePanel } from "./panels/CrossSliceJoinLifecyclePanel";
import { DialectAndGapInboxPanel } from "./panels/DialectAndGapInboxPanel";
import {
  type FamilyExplorerSubTab,
  FamilyOntologyExplorerPanel,
} from "./panels/FamilyOntologyExplorerPanel";
import { PreferencesAndHooksPanel } from "./panels/PreferencesAndHooksPanel";
import { ReleaseAndEpochSealPanel } from "./panels/ReleaseAndEpochSealPanel";
import { RulesFormulasSkillsDrawer } from "./panels/RulesFormulasSkillsDrawer";
import { SafetyAndStandardsPanel } from "./panels/SafetyAndStandardsPanel";
import { Stage2CompilerEngineBar } from "./panels/Stage2CompilerEngineBar";
import { Stage3UnifiedInboxPanel } from "./panels/Stage3UnifiedInboxPanel";
import { Stage5LiveOpsPanel } from "./panels/Stage5LiveOpsPanel";
import { StationeryReadinessCard } from "./panels/StationeryReadinessCard";
import { StationeryStudioPanel } from "./panels/StationeryStudioPanel";
import {
  StudioStageStepperHeader,
  type StudioStageNumber,
} from "./panels/StudioStageStepperHeader";
import { SupplyAdvisoryCopilotDrawer } from "./panels/SupplyAdvisoryCopilotDrawer";
import { SupplyCausalProofDagPanel } from "./panels/SupplyCausalProofDagPanel";
import {
  evaluateSupplyEpochOccConflict,
  SupplyOccRebaseBanner,
} from "./panels/SupplyOccRebaseBanner";
import { UnifiedWhatIfSandboxDrawer } from "./panels/UnifiedWhatIfSandboxDrawer";

export interface Screen5BCompilerShellProps {
  personaLens: PersonaLensSelection;
  canCurateTemplates: boolean;
  canSafetyApprove: boolean;
  currentPrincipalOid?: string | null;
  authAgeSeconds?: number | null;
  onRequestStepUpReauth?: () => void;
  onNavigateToScreen?: (
    screenId: WorkbenchScreenId,
    opts?: { opsSection?: OperationsSectionId }
  ) => void;
}

function parseInitialStageFromUrl(): StudioStageNumber | null {
  if (typeof window === "undefined") {
    return null;
  }
  if (window.location.pathname.startsWith("/auth/callback")) {
    return null;
  }
  const sp = new URLSearchParams(window.location.search);
  if (sp.has("code") || sp.has("state")) {
    return null;
  }
  const raw = Number.parseInt(sp.get("stage") ?? "", 10);
  if (raw >= 1 && raw <= 5) {
    return raw as StudioStageNumber;
  }
  return null;
}

export function Screen5BCompilerShell(props: Screen5BCompilerShellProps) {
  const {
    personaLens,
    canCurateTemplates,
    canSafetyApprove,
    currentPrincipalOid,
    authAgeSeconds = null,
    onRequestStepUpReauth,
    onNavigateToScreen,
  } = props;

  const initialStageFromUrlRef = useRef<StudioStageNumber | null>(parseInitialStageFromUrl());
  const autoLandedRef = useRef<boolean>(initialStageFromUrlRef.current !== null);
  const [activeStage, setActiveStage] = useState<StudioStageNumber>(
    initialStageFromUrlRef.current ?? 1
  );
  const [stageReadiness, setStageReadiness] = useState<CatalogStudioStageReadinessDto | null>(null);
  const [whatIfDrawerOpen, setWhatIfDrawerOpen] = useState<boolean>(false);
  const [stationeryModalOpen, setStationeryModalOpen] = useState<boolean>(false);
  const [postSealEpochCode, setPostSealEpochCode] = useState<string | null>(null);
  const loadedStagePayloadsRef = useRef<Set<StudioStageNumber>>(new Set());
  const [studioClusterC, setStudioClusterC] = useState<SupplyStudioGovernanceOverviewDto | null>(null);
  const [closureOverview, setClosureOverview] = useState<SupplyClosureOverviewDto | null>(null);
  const [availableVerticalPacks, setAvailableVerticalPacks] = useState<readonly AvailableVerticalPackDescriptorDto[]>([]);
  const [verticalPackBindings, setVerticalPackBindings] = useState<readonly VerticalPackBindingDto[]>([]);
  const [pendingPackProposals, setPendingPackProposals] = useState<readonly SupplyGovernanceProposalDto[]>([]);
  const [normativeDrafts, setNormativeDrafts] = useState<readonly NormativePackDraftDto[]>([]);
  const [lastNormativeProof, setLastNormativeProof] = useState<NormativeSymbolicProofReceiptDto | null>(null);
  const [stepUpVerifyOpen, setStepUpVerifyOpen] = useState<boolean>(false);
  const [stepUpActionLabel, setStepUpActionLabel] = useState<string | null>(null);
  const [rfsDrawerOpen, setRfsDrawerOpen] = useState<boolean>(false);
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState<boolean>(false);
  const [activeFamilySubTab, setActiveFamilySubTab] = useState<FamilyExplorerSubTab>("OVERVIEW");
  const [reanalyzingFamily, setReanalyzingFamily] = useState<boolean>(false);
  const [cadSimBusy, setCadSimBusy] = useState<boolean>(false);
  const [cadSimError, setCadSimError] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<RollingBuildWorkspaceSummaryDto | null>(null);
  const [families, setFamilies] = useState<CompiledFamilyExplorerCardDto[]>([]);
  const [archetypeCounts, setArchetypeCounts] = useState<Record<string, number>>({});
  const [canRunServer, setCanRunServer] = useState<boolean>(canCurateTemplates);
  const [selectedKey, setSelectedKey] = useState<{ code: string; partition: string } | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<CompiledFamilyExplorerDetailDto | null>(null);
  const [conflicts, setConflicts] = useState<ReconciliationConflictTicketDto[]>([]);
  const [safetyOverview, setSafetyOverview] = useState<SafetyStudioOverviewDto | null>(null);
  const [loadingSafety, setLoadingSafety] = useState<boolean>(false);
  const [preferencesOverview, setPreferencesOverview] = useState<PreferencesStudioOverviewDto | null>(null);
  const [loadingPreferences, setLoadingPreferences] = useState<boolean>(false);
  const [releaseOverview, setReleaseOverview] = useState<EpochReleaseOverviewDto | null>(null);
  const [loadingRelease, setLoadingRelease] = useState<boolean>(false);
  const [lastSealReceipt, setLastSealReceipt] = useState<EpochSealReceiptDto | null>(null);
  const [lastHotfixReceipt, setLastHotfixReceipt] = useState<EmergencyHotfixForkReceiptDto | null>(null);
  const [precedentOverview, setPrecedentOverview] = useState<PrecedentInboxOverviewDto | null>(null);
  const [loadingPrecedents, setLoadingPrecedents] = useState<boolean>(false);
  const [rebaseReceiptsList, setRebaseReceiptsList] = useState<OverlayRebaseReceiptViewDto[]>([]);
  const [guildOverview, setGuildOverview] = useState<GuildStudioOverviewDto | null>(null);
  const [cadSimulation, setCadSimulation] = useState<CadAndPadSimulationDto | null>(null);
  const [loadingGuild, setLoadingGuild] = useState<boolean>(false);

  const [morphologyFilter, setMorphologyFilter] = useState<"ALL" | CorpusMorphologyArchetypeCode>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState<string>("");
  const filterEffectMountedRef = useRef<boolean>(false);

  const [loadingList, setLoadingList] = useState<boolean>(true);
  const [loadingDetail, setLoadingDetail] = useState<boolean>(false);
  const [runningCompiler, setRunningCompiler] = useState<boolean>(false);
  const [detailRefreshSeq, setDetailRefreshSeq] = useState<number>(0);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [day1PackNotice, setDay1PackNotice] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [lastErrorCode, setLastErrorCode] = useState<string | null>(null);
  const [occConflict, setOccConflict] = useState<OccRebaseConflictSnapshot | null>(null);
  const [glossaryOpen, setGlossaryOpen] = useState<boolean>(false);
  const pendingSelectRef = useRef<{ code: string; partition: string } | null>(null);

  const sharedBitmapPoolRef = useRef<SharedPageBitmapLruPool<DecodedPageDrawable> | null>(null);
  if (!sharedBitmapPoolRef.current) {
    sharedBitmapPoolRef.current = createSharedPageBitmapLruPool(3);
  }

  // Post-SW-4 N04..N20 Glassbox panel state
  const [advisoryOpen, setAdvisoryOpen] = useState<boolean>(false);
  const [advisoryBusy, setAdvisoryBusy] = useState<boolean>(false);
  const [advisoryResponse, setAdvisoryResponse] = useState<SupplyAdvisoryResponseDto | null>(null);
  const [causalProofDag, setCausalProofDag] = useState<FamilyCausalProofDagDto | null>(null);
  const [dagLoading, setDagLoading] = useState<boolean>(false);
  const [diagnosticProposals, setDiagnosticProposals] = useState<CompilerDiagnosticProposalDto[]>([]);
  const [diagnosticsLoading, setDiagnosticsLoading] = useState<boolean>(false);
  const [acceptingProposalId, setAcceptingProposalId] = useState<string | null>(null);
  const [joinDryRunResult, setJoinDryRunResult] = useState<CrossSliceJoinDryRunResultDto | null>(null);
  const [joinBusy, setJoinBusy] = useState<boolean>(false);
  const [recallBlastRadiusReport, setRecallBlastRadiusReport] = useState<RecallBlastRadiusReportViewDto | null>(null);
  const [recallAcknowledged, setRecallAcknowledged] = useState<boolean>(false);

  // Quick Look `BpsCanvasViewport` PDF `[bbox]` jump state
  const [quickLookManifest, setQuickLookManifest] = useState<ArtifactOpticalManifestDto | null>(null);
  const [quickLookFocus, setQuickLookFocus] = useState<SpotlightTargetDto | null>(null);
  const [quickLookBusy, setQuickLookBusy] = useState<boolean>(false);

  function captureShellError(err: unknown, occSource?: string): void {
    const occ = evaluateSupplyEpochOccConflict(err, occSource ?? "Supply Studio Mutation");
    if (occ) {
      setOccConflict(occ);
    }
    const payload = err instanceof ApiHttpError ? err.detailPayload : undefined;
    setLastErrorCode(extractApiErrorCode(payload));
    setErrorMessage(err instanceof Error ? err.message : String(err));
  }

  const effectiveCanRun =
    canCurateTemplates &&
    canRunServer &&
    (personaLens === "ALL" || personaLens === "CATALOG_STEWARD");

  const effectiveCanSafetyApprove =
    canSafetyApprove &&
    (safetyOverview?.can_safety_approve ?? canSafetyApprove) &&
    (personaLens === "ALL" || personaLens === "SAFETY_APPROVER");

  const effectiveCanCuratePreferences =
    canCurateTemplates &&
    (preferencesOverview?.can_curate_preferences ?? canCurateTemplates) &&
    (personaLens === "ALL" || personaLens === "CATALOG_STEWARD");

  const effectiveCanStewardSeal =
    canCurateTemplates &&
    (releaseOverview?.can_steward_seal ?? canCurateTemplates) &&
    (personaLens === "ALL" || personaLens === "CATALOG_STEWARD");

  const effectiveCanSafetyCosign =
    canSafetyApprove &&
    (releaseOverview?.can_safety_cosign ?? canSafetyApprove) &&
    (personaLens === "ALL" || personaLens === "SAFETY_APPROVER");

  async function loadPreferencesOverview(familyCode?: string, partition?: string): Promise<void> {
    setLoadingPreferences(true);
    try {
      const pOv = await fetchPreferencesStudioOverview(personaLens, { familyCode, partition });
      setPreferencesOverview(pOv);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingPreferences(false);
    }
  }

  async function loadReleaseOverview(): Promise<void> {
    setLoadingRelease(true);
    try {
      const rOv = await fetchEpochReleaseOverview(personaLens);
      setReleaseOverview(rOv);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingRelease(false);
    }
  }

  async function loadCompilerOverview(preferredCode?: string | null): Promise<void> {
    setLoadingList(true);
    setErrorMessage(null);
    setDay1PackNotice(null);
    const pendingTarget = pendingSelectRef.current;
    pendingSelectRef.current = null;
    try {
      const overview = await fetchCompilerFamiliesOverview(personaLens, {
        morphology: morphologyFilter,
        q: debouncedSearchQuery,
      });
      const readiness = overview.stage_readiness ?? overview.workspace.stage_readiness ?? null;
      setWorkspace(overview.workspace);
      setStageReadiness(readiness);
      setFamilies(overview.families);
      setArchetypeCounts(overview.archetype_counts);
      setCanRunServer(overview.can_run_compiler);

      if (readiness && !readiness.vertical_pack_bound) {
        setDay1PackNotice(
          "Bind an installed Stratum-β domain standards pack in Stage 1 to unlock full compilation and safety verification."
        );
      }

      if (!autoLandedRef.current && readiness) {
        autoLandedRef.current = true;
        const compiledCnt = overview.workspace.compiled_family_count ?? 0;
        const hasEpoch = Boolean(overview.workspace.active_epoch_code);
        const setupDone = Boolean(readiness.vertical_pack_bound && readiness.all_packs_ratified);
        const safetyPending = (readiness.safety_red_queue_count ?? 0) > 0;
        const stewardPending = (readiness.steward_amber_queue_count ?? 0) > 0;
        let targetStage: StudioStageNumber = 1;
        if (effectiveCanSafetyApprove && !effectiveCanCuratePreferences) {
          if (!setupDone) {
            targetStage = 1;
          } else if (safetyPending) {
            targetStage = 3;
          } else if (compiledCnt > 0 && !hasEpoch) {
            targetStage = 4;
          } else {
            targetStage = 1;
          }
        } else if (!setupDone) {
          targetStage = 1;
        } else if (compiledCnt === 0) {
          targetStage = 2;
        } else if (safetyPending || stewardPending) {
          targetStage = 3;
        } else if (!hasEpoch) {
          targetStage = 4;
        } else {
          targetStage = 2;
        }
        setActiveStage(targetStage);
      }

      const targetCode =
        preferredCode ??
        pendingTarget?.code ??
        (selectedKey && overview.families.some((f) => f.family_code === selectedKey.code)
          ? selectedKey.code
          : overview.families[0]?.family_code ?? null);

      if (targetCode) {
        const matched = overview.families.find((f) => f.family_code === targetCode);
        const part = matched?.variant_partition_key ?? pendingTarget?.partition ?? "ROOT";
        setSelectedKey({ code: targetCode, partition: part });
      } else {
        setSelectedKey(null);
        setSelectedDetail(null);
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingList(false);
    }
  }

  async function loadStage1PrimaryAndSecondary(includeSecondary: boolean): Promise<void> {
    setLoadingSafety(true);
    try {
      const sOv = await fetchSafetyStudioOverview(personaLens);
      setSafetyOverview(sOv);
      if (includeSecondary) {
        const [availRes, studioAvailRes, bindRes, propRes, draftsRes, pOv] = await Promise.all([
          fetchAvailableVerticalPacks(personaLens).catch((err: unknown) => {
            reportUiDiagnosticError("5B.availableVerticalPacks", err, { quietConsoleOnly: true });
            return { packs: [] as readonly AvailableVerticalPackDescriptorDto[] };
          }),
          fetchNormativeStudioAvailablePacks(personaLens).catch((err: unknown) => {
            reportUiDiagnosticError("5B.normativeAvailablePacks", err, { quietConsoleOnly: true });
            return { packs: [] as readonly AvailableVerticalPackDescriptorDto[] };
          }),
          fetchVerticalPackBindings(personaLens).catch((err: unknown) => {
            reportUiDiagnosticError("5B.verticalPackBindings", err, { quietConsoleOnly: true });
            return { bindings: [] as readonly VerticalPackBindingDto[] };
          }),
          fetchSupplyGovernanceProposals(personaLens, { status: "PENDING_PEER" }).catch((err: unknown) => {
            reportUiDiagnosticError("5B.packProposals", err, { quietConsoleOnly: true });
            return { proposals: [] as readonly SupplyGovernanceProposalDto[] };
          }),
          fetchNormativePackDrafts(personaLens).catch((err: unknown) => {
            reportUiDiagnosticError("5B.normativeDrafts", err, { quietConsoleOnly: true });
            return { drafts: [] as readonly NormativePackDraftDto[] };
          }),
          fetchPreferencesStudioOverview(personaLens).catch((err: unknown) => {
            reportUiDiagnosticError("5B.preferencesOverview", err, { quietConsoleOnly: true });
            return null;
          }),
        ]);
        const merged = new Map<string, AvailableVerticalPackDescriptorDto>();
        for (const pk of [...availRes.packs, ...studioAvailRes.packs]) {
          merged.set(`${pk.pack_code}@${pk.pack_version}`, pk);
        }
        if (merged.size > 0) {
          setAvailableVerticalPacks(Array.from(merged.values()));
        }
        setVerticalPackBindings(bindRes.bindings);
        setPendingPackProposals(
          propRes.proposals.filter((p) => p.proposal_kind === "VERTICAL_PACK_BINDING_MUTATION")
        );
        setNormativeDrafts(draftsRes.drafts);
        if (pOv) {
          setPreferencesOverview(pOv);
        }
      }
    } catch (err) {
      captureShellError(err, "Stage 1 Overview");
    } finally {
      setLoadingSafety(false);
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    loadedStagePayloadsRef.current.clear();
    void loadCompilerOverview();
  }, [personaLens]);

  useEffect(() => {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/auth/callback")) {
      const sp = new URLSearchParams(window.location.search);
      if (!sp.has("code") && !sp.has("state")) {
        sp.set("stage", String(activeStage));
        const nextUrl = `${window.location.pathname}?${sp.toString()}${window.location.hash}`;
        window.history.replaceState(null, "", nextUrl);
      }
    }
    if (loadedStagePayloadsRef.current.has(activeStage)) {
      return;
    }
    loadedStagePayloadsRef.current.add(activeStage);
    if (activeStage === 1) {
      void loadStage1PrimaryAndSecondary(false);
    } else if (activeStage === 2) {
      void fetchGuildStudioOverview(personaLens)
        .then(setGuildOverview)
        .catch((err) => captureShellError(err, "Guild Studio Overview"));
    } else if (activeStage === 3) {
      void Promise.all([
        fetchSupplyStudioGovernanceOverview(personaLens).then(setStudioClusterC),
        fetchCompilerConflictTickets(personaLens, false).then((r) => setConflicts(r.conflicts)),
        fetchCompilerDiagnosticProposals(personaLens, { buildId: workspace?.build_id }).then((r) =>
          setDiagnosticProposals(r.proposals)
        ),
        fetchSafetyStudioOverview(personaLens).then(setSafetyOverview),
        fetchPreferencesStudioOverview(personaLens).then(setPreferencesOverview),
        fetchGuildStudioOverview(personaLens).then(setGuildOverview),
        fetchPrecedentsInboxOverview(personaLens).then(setPrecedentOverview),
        // Same filter as Stage 1: this list is the pack-binding proposals only.
        fetchSupplyGovernanceProposals(personaLens).then((r) =>
          setPendingPackProposals(
            r.proposals.filter((p) => p.proposal_kind === "VERTICAL_PACK_BINDING_MUTATION")
          )
        ),
      ]).catch((err) => captureShellError(err, "Stage 3 Inbox"));
    } else if (activeStage === 4) {
      const hasEpoch = Boolean(releaseOverview?.active_epoch ?? workspace?.active_epoch_code);
      const tasks: Promise<unknown>[] = [
        loadReleaseOverview(),
        fetchSupplyClosureOverview(personaLens).then(setClosureOverview),
      ];
      // The recall preview is loaded by its own effect below: when Stage 4 is opened from the
      // URL or after a refresh, the build id and active epoch are not known yet at this point.
      void hasEpoch;
      void Promise.all(tasks).catch((err) => captureShellError(err, "Stage 4 Verify & Seal"));
    } else if (activeStage === 5) {
      const tasks: Promise<unknown>[] = [
        fetchSupplyClosureOverview(personaLens).then(setClosureOverview),
        fetchPrecedentsInboxOverview(personaLens).then(setPrecedentOverview),
        fetchGuildStudioOverview(personaLens).then(setGuildOverview),
      ];
      if (!releaseOverview) {
        tasks.push(loadReleaseOverview());
      }
      void Promise.all(tasks).catch((err) => captureShellError(err, "Stage 5 Live Ops"));
    }
  }, [activeStage, personaLens]);

  useEffect(() => {
    if (!filterEffectMountedRef.current) {
      filterEffectMountedRef.current = true;
      return;
    }
    let cancelled = false;
    setLoadingList(true);
    void fetchCompilerFamiliesOverview(personaLens, {
      morphology: morphologyFilter,
      q: debouncedSearchQuery,
    })
      .then((overview) => {
        if (cancelled) {
          return;
        }
        setWorkspace(overview.workspace);
        setFamilies(overview.families);
        setArchetypeCounts(overview.archetype_counts);
        setCanRunServer(overview.can_run_compiler);
        if (
          selectedKey &&
          overview.families.some((f) => f.family_code === selectedKey.code)
        ) {
          return;
        }
        const nextFam = overview.families[0];
        if (nextFam) {
          setSelectedKey({
            code: nextFam.family_code,
            partition: nextFam.variant_partition_key ?? "ROOT",
          });
        } else {
          setSelectedKey(null);
          setSelectedDetail(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMessage(err instanceof Error ? err.message : String(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingList(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [morphologyFilter, debouncedSearchQuery]);

  useEffect(() => {
    if (activeStage !== 2 || !selectedKey) {
      if (!selectedKey) {
        setSelectedDetail(null);
      }
      return;
    }
    let cancelled = false;
    setLoadingDetail(true);
    void fetchCompiledFamilyDetail(personaLens, selectedKey.code, selectedKey.partition)
      .then((res) => {
        if (!cancelled) {
          setSelectedDetail(res.detail);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMessage(err instanceof Error ? err.message : String(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingDetail(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeStage, personaLens, selectedKey?.code, selectedKey?.partition, detailRefreshSeq, workspace?.build_id]);

  async function handleRunCompiler(forceReextract: boolean = false): Promise<void> {
    setRunningCompiler(true);
    setErrorMessage(null);
    setToastMessage(null);
    try {
      const res = await postRunSupplyCompiler(personaLens, {
        bootstrapIfEmpty: false,
        forceReextractActiveSlices: forceReextract,
      });
      setToastMessage(
        `Compiled ${res.report.compiled_family_count} families (${res.report.gate_g2_verified_count}/${res.report.compiled_family_count} Gate G2 verified · ${res.report.bootstrap_seeded_slices} slices digested · ${res.report.oem_tuple_row_count} OEM rows · ₹0 LLM).`
      );
      await loadCompilerOverview(selectedKey?.code ?? null);
      setDetailRefreshSeq((n) => n + 1);
    } catch (err) {
      captureShellError(err, "Run Supply Compiler");
    } finally {
      setRunningCompiler(false);
    }
  }

  async function handleReanalyzeFamily(
    familyCode: string,
    sliceId: string,
    partition: string = "ROOT"
  ): Promise<void> {
    setReanalyzingFamily(true);
    setErrorMessage(null);
    try {
      await postEnqueueFamilyGuildReanalysis(personaLens, {
        familyCode,
        sliceId,
        variantPartitionKey: partition,
      });
      setToastMessage(`Enqueued 6-Agent Guild reanalysis for ${familyCode} (${sliceId}).`);
      const freshGuild = await fetchGuildStudioOverview(personaLens);
      setGuildOverview(freshGuild);
      await loadCompilerOverview(familyCode);
      setDetailRefreshSeq((n) => n + 1);
    } catch (err) {
      captureShellError(err, "Re-Analyze Family With Guild");
    } finally {
      setReanalyzingFamily(false);
    }
  }

  async function handleBackfillGuild(): Promise<void> {
    setErrorMessage(null);
    setLoadingGuild(true);
    try {
      const targetEpochCode =
        releaseOverview?.suggested_epoch_code ??
        releaseOverview?.active_epoch?.epoch_code ??
        "EPOCH-CANDIDATE-GUILD";
      const res = await postPromotePrecedentBackfillEpoch(personaLens, targetEpochCode);
      setGuildOverview(res.overview);
      setToastMessage(
        `Backfilled ${res.consumer_group ?? "guild"} candidate build (${res.salted_backfill_delta_kind ?? "INCREMENTAL"}) at ₹${res.ocr_reextraction_spend_micro_inr ?? 0} OCR.`
      );
      await loadCompilerOverview(selectedKey?.code);
    } catch (err) {
      captureShellError(err, "Precedent Backfill Promote");
    } finally {
      setLoadingGuild(false);
    }
  }

  function handleAskSteerFromSuperscript(familyCode: string): void {
    const match = families.find((f) => f.family_code.toUpperCase() === familyCode.toUpperCase());
    if (match) {
      setSelectedKey({ code: match.family_code, partition: match.variant_partition_key });
    }
    setAdvisoryOpen(true);
  }

  async function handleJumpToProvenance(prov: SpatialProvenanceRefDto, label: string): Promise<void> {
    setQuickLookBusy(true);
    setErrorMessage(null);
    try {
      const resolvedArtifactId = prov.artifact_id;
      const focusPage = Math.max(1, prov.page_number || 1);

      let manifest: ArtifactOpticalManifestDto | null = null;
      if (resolvedArtifactId) {
        try {
          manifest = await fetchArtifactOpticalManifest(personaLens, resolvedArtifactId, {
            focusPage,
            progressive: true,
            includeAllPageAnchors: false,
          });
        } catch {
          manifest = null;
        }
      }

      if (!manifest && prov.filename) {
        const inv = await fetchSupplyArtifactsInventory(personaLens, {
          q: prov.filename,
          limit: 10,
        });
        const exact =
          inv.artifacts.find((a) => a.original_filename.toLowerCase() === prov.filename.toLowerCase()) ??
          inv.artifacts[0];
        if (exact) {
          manifest = await fetchArtifactOpticalManifest(personaLens, exact.artifact_id, {
            focusPage,
            progressive: true,
            includeAllPageAnchors: false,
          });
        }
      }

      if (!manifest) {
        setErrorMessage(
          `Brochure "${prov.filename || label}" has no cached 300-DPI optical pages in this workspace yet.`
        );
        return;
      }

      setQuickLookFocus({
        unit_index: focusPage,
        anchor_id: prov.anchor_id ?? "",
        sub_span_ref: label,
        bbox_bps: {
          x0_bps: prov.bbox_bps.x0_bps,
          y0_bps: prov.bbox_bps.y0_bps,
          x1_bps: prov.bbox_bps.x1_bps,
          y1_bps: prov.bbox_bps.y1_bps,
          poly8_bps: null,
        },
      });
      setQuickLookManifest(manifest);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setQuickLookBusy(false);
    }
  }

  // Pre-seal recall preview. Loaded whenever Stage 4 is showing and the build and active
  // epoch are known, whichever of them arrives last.
  const recallPreviewBuildId = workspace?.build_id ?? null;
  const recallPreviewEpochCode =
    releaseOverview?.active_epoch?.epoch_code ?? workspace?.active_epoch_code ?? null;
  const [recallPreviewLoadedKey, setRecallPreviewLoadedKey] = useState<string | null>(null);
  const recallPreviewKey =
    recallPreviewBuildId && recallPreviewEpochCode
      ? `${personaLens}|${recallPreviewBuildId}|${recallPreviewEpochCode}`
      : null;
  useEffect(() => {
    if (activeStage !== 4 || !recallPreviewKey || !recallPreviewBuildId) {
      return;
    }
    let cancelled = false;
    setRecallBlastRadiusReport(null);
    setRecallAcknowledged(false);
    setRecallPreviewLoadedKey(null);
    fetchRecallBlastRadiusPreview(personaLens, recallPreviewBuildId)
      .then((rep) => {
        if (cancelled) {
          return;
        }
        setRecallBlastRadiusReport(rep);
        setRecallAcknowledged(false);
        setRecallPreviewLoadedKey(recallPreviewKey);
      })
      .catch((err) => {
        if (!cancelled) {
          captureShellError(err, "Recall Blast-Radius Preview");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeStage, recallPreviewKey]);
  // With an active epoch, sealing waits for the preview: without it nobody has seen (or been
  // asked to acknowledge) which families and open quotes the new epoch recalls.
  const recallPreviewPending = Boolean(recallPreviewKey) && recallPreviewLoadedKey !== recallPreviewKey;

  // An action that was stopped for identity verification, to be run once the sign-in is fresh.
  const stepUpReplayRef = useRef<{ label: string; armedAtMs: number; run: () => void } | null>(null);
  useEffect(() => {
    const pending = stepUpReplayRef.current;
    if (!pending || isStepUpAuthStale(authAgeSeconds)) {
      return;
    }
    stepUpReplayRef.current = null;
    // An old request is not replayed: the steward verified for something else since.
    if (Date.now() - pending.armedAtMs <= 10 * 60_000) {
      pending.run();
    }
  }, [authAgeSeconds]);
  useEffect(() => {
    // The sheet opened for a different action: the earlier pending one is abandoned.
    if (stepUpVerifyOpen && stepUpReplayRef.current && stepUpReplayRef.current.label !== stepUpActionLabel) {
      stepUpReplayRef.current = null;
    }
  }, [stepUpVerifyOpen, stepUpActionLabel]);

  const stage1Complete = Boolean(
    stageReadiness?.vertical_pack_bound && stageReadiness?.all_packs_ratified
  );
  const activeEpochCode =
    releaseOverview?.active_epoch?.epoch_code ?? workspace?.active_epoch_code ?? null;
  const hasActiveEpoch = Boolean(activeEpochCode);

  const priorityBannerKind:
    | "QUICK_LOOK"
    | "OCC"
    | "ERROR"
    | "TOAST"
    | "STANDARDS"
    | "CS1"
    | "DAY1_PREVIEW"
    | "DAY1_NOTICE"
    | null = quickLookBusy
    ? "QUICK_LOOK"
    : occConflict
      ? "OCC"
      : errorMessage
        ? "ERROR"
        : toastMessage
          ? "TOAST"
          : safetyOverview &&
              (!safetyOverview.all_packs_ratified ||
                safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count > 0 ||
                safetyOverview.certificate_expiry_banner.expiring_30d_urgent_count > 0 ||
                safetyOverview.certificate_expiry_banner.expiring_60d_amber_count > 0)
            ? "STANDARDS"
            : workspace && (workspace.uncommitted_staged_slice_count ?? 0) > 0
              ? "CS1"
              : workspace &&
                  (workspace.is_persisted_build === false ||
                    workspace.build_state === "UNINITIALIZED_PREVIEW")
                ? "DAY1_PREVIEW"
                : day1PackNotice
                  ? "DAY1_NOTICE"
                  : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="screen-5b-compiler-shell">
      <StudioStageStepperHeader
        activeStage={activeStage}
        onSelectStage={setActiveStage}
        workspace={workspace}
        stageReadiness={stageReadiness}
        releaseOverview={releaseOverview}
        canSafetyApprove={effectiveCanSafetyApprove}
        postSealEpochCode={postSealEpochCode}
        rollingBuildBadge={
          workspace ? (
            <span
              data-testid="rolling-build-id-pill"
              style={{
                fontSize: "11px",
                fontFamily: "var(--ap-mono)",
                padding: "3px 9px",
                borderRadius: "999px",
                background: "#F5F5F7",
                color: "#424245",
              }}
            >
              Build {workspace.build_id.slice(0, 8)}
            </span>
          ) : null
        }
        onOpenGlossary={() => setGlossaryOpen(true)}
        onNavigateToLookup={() => onNavigateToScreen?.("screen-5c-reference-desk")}
        onNavigateToUat={() => onNavigateToScreen?.("screen-3-uat")}
        onNavigateToControlPlaneSafety={() =>
          onNavigateToScreen?.("screen-4-ops-finops", { opsSection: "SAFETY_AUTONOMY" })
        }
      />

      {/* Single Priority-Ordered Operational Banner Strip (<= 1 banner visible) */}
      {priorityBannerKind === "QUICK_LOOK" && (
        <div
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#EBF5FF",
            border: "1px solid #BFDBFE",
            color: "#0071E3",
            fontSize: "12.5px",
          }}
        >
          Opening 300-DPI brochure page &amp; highlighting [bbox] anchor…
        </div>
      )}

      {priorityBannerKind === "OCC" && occConflict && (
        <SupplyOccRebaseBanner
          conflict={occConflict}
          isReloading={loadingList}
          onReloadSnapshot={() => {
            setOccConflict(null);
            void loadCompilerOverview(selectedKey?.code ?? null);
          }}
          onDismiss={() => setOccConflict(null)}
        />
      )}

      {priorityBannerKind === "ERROR" && errorMessage && (
        <div
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#FEF2F2",
            border: "1px solid #FCA5A5",
            color: "#B91C1C",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <span>{errorMessage}</span>
          {((lastErrorCode === "STEP_UP_REAUTH_REQUIRED" ||
            errorMessage.includes("STEP_UP_REAUTH_REQUIRED")) &&
            onRequestStepUpReauth) ? (
            <button
              type="button"
              data-testid="step-up-reauth-cta-btn"
              class="ap-btn ap-btn-primary ap-btn-sm"
              onClick={onRequestStepUpReauth}
            >
              Re-Verify Identity (≤ 15m Step-Up)
            </button>
          ) : (
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setErrorMessage(null)}>
              Dismiss
            </button>
          )}
        </div>
      )}

      {priorityBannerKind === "TOAST" && toastMessage && (
        <div
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#E8F8EE",
            border: "1px solid #BBF7D0",
            color: "#15803D",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span>{toastMessage}</span>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setToastMessage(null)}>
            Dismiss
          </button>
        </div>
      )}

      {priorityBannerKind === "STANDARDS" && safetyOverview && (
        <div
          data-testid="cert-expiry-banner"
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background:
              safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count > 0
                ? "#FEF2F2"
                : "#FFFDF5",
            border: `1px solid ${
              safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count > 0
                ? "#FCA5A5"
                : "#FDE68A"
            }`,
            color:
              safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count > 0
                ? "#B91C1C"
                : "#B45309",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: "7px" }}>
            <AlertIcon size={14} />
            <span>
              {!safetyOverview.all_packs_ratified
                ? "Safety Standards Gate: Industry Stratum-β standards packs await SAFETY_APPROVER Ed25519 ratification."
                : ""}
              {safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count > 0
                ? ` ${safetyOverview.certificate_expiry_banner.expired_or_revoked_red_count} expired/revoked statutory certificate(s) blocked (RED).`
                : ""}
              {safetyOverview.certificate_expiry_banner.expiring_30d_urgent_count +
                safetyOverview.certificate_expiry_banner.expiring_60d_amber_count >
              0
                ? ` ${
                    safetyOverview.certificate_expiry_banner.expiring_30d_urgent_count +
                    safetyOverview.certificate_expiry_banner.expiring_60d_amber_count
                  } certificate(s) expiring within 60 days (AMBER).`
                : ""}
            </span>
          </span>
          {activeStage !== 1 && (
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setActiveStage(1)}>
              Open Stage 1
            </button>
          )}
        </div>
      )}

      {priorityBannerKind === "CS1" && workspace && (
        <div
          data-testid="cs1-unratified-cohort-banner"
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#FFFDF5",
            border: "1px solid #FDE68A",
            color: "#92400E",
            fontSize: "12.5px",
            display: "flex",
            alignItems: "center",
            gap: "7px",
          }}
        >
          <AlertIcon size={14} />
          <span>
            <strong>Published Catalog Cohort Fence:</strong> {workspace.uncommitted_staged_slice_count} staged brochure slice(s) in{" "}
            <strong>Catalogs (Screen 5A)</strong> are not yet published — publish in Screen 5A before compiling in Stage 2.
          </span>
        </div>
      )}

      {priorityBannerKind === "DAY1_PREVIEW" && workspace && (
        <div
          data-testid="uninitialized-preview-banner"
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#EBF5FF",
            border: "1px solid #BFDBFE",
            color: "#1E40AF",
            fontSize: "12.5px",
            display: "flex",
            alignItems: "center",
            gap: "7px",
          }}
        >
          <AlertIcon size={14} />
          <span>
            <strong>Day-1 Reference Preview (Read-Only):</strong> Showing built-in <code>Stratum-β</code> defaults with zero database writes (`UNINITIALIZED_PREVIEW`). Bind and ratify standards in Stage 1, then run compilation in Stage 2.
          </span>
        </div>
      )}

      {priorityBannerKind === "DAY1_NOTICE" && day1PackNotice && (
        <div
          data-testid="day1-vertical-pack-notice"
          style={{
            padding: "10px 16px",
            borderRadius: "10px",
            background: "#EFF6FF",
            border: "1px solid #BFDBFE",
            color: "#1D4ED8",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "10px",
          }}
        >
          <span>
            <strong>Day-1 Domain Pack Setup:</strong> {day1PackNotice}
          </span>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setDay1PackNotice(null)}>
            Dismiss
          </button>
        </div>
      )}

      <RulesFormulasSkillsDrawer
        open={rfsDrawerOpen}
        canCurate={effectiveCanCuratePreferences}
        compiledFamilyCodes={families.map((f) => f.family_code)}
        defaultFamilyCode={selectedKey?.code ?? families[0]?.family_code ?? ""}
        onClose={() => setRfsDrawerOpen(false)}
        onDraftRuleWithCopilot={(params) => postCopilotDraftRulePills(personaLens, params)}
        onStageRule={async (params) => {
          const res = await postStageStewardRuleOverlay(personaLens, params);
          setStudioClusterC(res.overview);
          setToastMessage(
            `Rule staged (${res.overlay.lifecycle_state}) for ${res.overlay.family_code} with 4 verified boundary witnesses!`
          );
          return res.overlay;
        }}
        onRegisterFormula={async (payload) => {
          setErrorMessage(null);
          try {
            const res = await postRegisterVerifiedFormulaExpression(personaLens, payload);
            setToastMessage(
              `Verified SI formula ${res.formula_code} (${res.status}) against base-10 Decimal AST.`
            );
            setRfsDrawerOpen(false);
          } catch (err) {
            captureShellError(err, "Register Verified Formula");
          }
        }}
        onUpsertSkillPlaybook={async (payload) => {
          setErrorMessage(null);
          try {
            await postUpsertScenarioSkillPlaybook(personaLens, payload);
            setToastMessage(`Verified Check C11 skill playbook '${payload.skill_slug}' (${payload.target_guild_cell}).`);
            setRfsDrawerOpen(false);
          } catch (err) {
            captureShellError(err, "Upsert Scenario Skill Playbook");
          }
        }}
      />

      {activeStage === 3 ? (
        <Stage3UnifiedInboxPanel
          compiledFamilies={families}
          governanceOverview={studioClusterC}
          guildOverview={guildOverview}
          diagnostics={diagnosticProposals}
          precedentOverview={precedentOverview}
          loadingDiagnostics={diagnosticsLoading}
          acceptingProposalId={acceptingProposalId}
          isStepUpStale={isStepUpAuthStale(authAgeSeconds)}
          canCurate={effectiveCanCuratePreferences}
          canSafetyApprove={effectiveCanSafetyApprove}
          currentPrincipalOid={currentPrincipalOid}
          pendingHydrotestCount={stageReadiness?.unpinned_hydrotest_count ?? 0}
          pendingPackProposalCount={pendingPackProposals.filter((p) => p.status === "PENDING_PEER").length}
          openRedConflictCount={stageReadiness?.open_safety_conflict_count ?? 0}
          onGoToStage1={() => setActiveStage(1)}
          onGoToStage2={() => setActiveStage(2)}
          onOpenRulesFormulasSkills={() => setRfsDrawerOpen(true)}
          onOpenCopilot={() => setAdvisoryOpen((v) => !v)}
          onTriggerStepUpReauth={() => {
            setStepUpActionLabel("Safety Sign-Off Confirmation");
            setStepUpVerifyOpen(true);
          }}
          onCosignSafetyEnvelope={(familyCode) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel(`Co-Sign ${familyCode} Safety Envelope`);
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            void postCosignFamilySafetyEnvelope(personaLens, { familyCode })
              .then((res) => {
                setGuildOverview(res.overview);
                setToastMessage(`Safety Approver co-signed Safety Envelope for ${familyCode}.`);
              })
              .catch((err) => captureShellError(err, "Co-Sign Safety Envelope"));
          }}
          onCountersignOverlay={(overlayId) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel("Countersign Safety Rule Overlay");
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            void postCountersignPendingSafetyOverlay(personaLens, overlayId)
              .then((res) => {
                setStudioClusterC(res.overview);
                setToastMessage(`Activated Lane-2 safety rule ${res.overlay.family_code} via peer co-signature.`);
              })
              .catch((err) => captureShellError(err, "Safety Co-Sign"));
          }}
          onCountersignEpochProposal={(expectedSha256) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel("Countersign Epoch Proposal");
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            void postSealThreeLaneEpoch(personaLens, {
              lane2Action: "COUNTERSIGN_AND_SEAL",
              expectedCandidateStateSha256: expectedSha256,
            })
              .then((res) => {
                setStudioClusterC(res.overview);
                setToastMessage("Countersigned and sealed Lane-2 Epoch proposal.");
              })
              .catch((err) => captureShellError(err, "Lane-2 Epoch Countersign"));
          }}
          onRefreshDiagnostics={() => {
            setDiagnosticsLoading(true);
            void fetchCompilerDiagnosticProposals(personaLens, {
              buildId: workspace?.build_id,
            })
              .then((res) => setDiagnosticProposals(res.proposals))
              .catch((err) => captureShellError(err, "Load Compiler Diagnostics"))
              .finally(() => setDiagnosticsLoading(false));
          }}
          onAcceptDiagnostic={(params) => {
            setAcceptingProposalId(params.proposalId);
            void postAcceptDiagnosticProposal(personaLens, params.proposalId, {
              expectedFamilyEpoch: params.expectedFamilyEpoch,
              rationale: params.rationale,
              humanWitnessConfirmed: params.humanWitnessConfirmed,
            })
              .then((res) => {
                setToastMessage(
                  `Accepted diagnostic ${res.proposal_id} -> overlay ${res.created_overlay_id} (${res.outcome_status}).`
                );
                return fetchCompilerDiagnosticProposals(personaLens, {
                  buildId: workspace?.build_id,
                }).then((list) => setDiagnosticProposals(list.proposals));
              })
              .catch((err) => captureShellError(err, "Accept Compiler Diagnostic"))
              .finally(() => setAcceptingProposalId(null));
          }}
          onPromoteNomination={(nominationId, targetScope, partnerCode) => {
            setErrorMessage(null);
            void postPromoteFieldNomination(personaLens, nominationId, {
              targetScope,
              partnerCode,
            })
              .then((res) => {
                setStudioClusterC(res.overview);
                setToastMessage(`Promoted field nomination for ${res.nomination.family_code} -> ${targetScope}.`);
              })
              .catch((err) => captureShellError(err, "Field Nomination Promotion"));
          }}
          onAskSteer={handleAskSteerFromSuperscript}
          onJumpToBbox={(target) => {
            void handleJumpToProvenance(
              {
                artifact_id: target.artifactId,
                filename: "",
                page_number: target.pageNumber,
                anchor_id: null,
                bbox_bps: {
                  x0_bps: target.normBbox[0],
                  y0_bps: target.normBbox[1],
                  x1_bps: target.normBbox[2],
                  y1_bps: target.normBbox[3],
                },
                premise_sha256: "",
              },
              target.label
            );
          }}
        />
      ) : activeStage === 2 ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <Stage2CompilerEngineBar
            workspace={workspace}
            guildOverview={guildOverview}
            canRunCompiler={effectiveCanRun}
            runningCompiler={runningCompiler || loadingGuild}
            reanalyzingFamily={reanalyzingFamily}
            selectedFamilyCode={selectedDetail?.family_code ?? selectedKey?.code ?? null}
            needsAttentionCount={families.filter((f) => f.open_conflict_count > 0 || !f.gate_g2_passed).length}
            needsAttentionFilter={needsAttentionOnly}
            onToggleNeedsAttentionFilter={() => setNeedsAttentionOnly((v) => !v)}
            onRunCompiler={(forceReextract) => void handleRunCompiler(forceReextract)}
            onBackfillGuild={() => void handleBackfillGuild()}
            onReanalyzeSelectedFamily={() => {
              const famCode = selectedDetail?.family_code ?? selectedKey?.code;
              if (!famCode) return;
              const sliceId = selectedDetail?.source_slices?.[0]?.slice_id ?? famCode;
              void handleReanalyzeFamily(famCode, sliceId, selectedDetail?.variant_partition_key ?? "ROOT");
            }}
            compileActions={
              <>
                <button
                  type="button"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  data-testid="run-compiler-btn"
                  disabled={!effectiveCanRun || runningCompiler}
                  onClick={() => void handleRunCompiler(false)}
                >
                  <RefreshIcon size={13} />
                  <span>{runningCompiler ? "Compiling Slices…" : "Fast Table Compile (₹0 LLM)"}</span>
                </button>
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  data-testid="force-reextract-compiler-btn"
                  disabled={!effectiveCanRun || runningCompiler}
                  title="Re-read all active brochure anchors & lower every family partition (₹0 LLM)"
                  onClick={() => void handleRunCompiler(true)}
                >
                  <RefreshIcon size={13} />
                  <span>Rebuild Slices</span>
                </button>
              </>
            }
          />
          <FamilyOntologyExplorerPanel
            workspace={workspace}
            families={families}
            archetypeCounts={archetypeCounts}
            selectedDetail={selectedDetail}
            conflicts={conflicts}
            loadingList={loadingList}
            loadingDetail={loadingDetail}
            morphologyFilter={morphologyFilter}
            searchQuery={searchQuery}
            needsAttentionOnly={needsAttentionOnly}
            onToggleNeedsAttentionOnly={() => setNeedsAttentionOnly((v) => !v)}
            activeSubTab={activeFamilySubTab}
            onChangeSubTab={(tab) => {
              setActiveFamilySubTab(tab);
              if (tab === "PROOF_DAG" && selectedKey) {
                setDagLoading(true);
                void fetchFamilyCausalProofDag(personaLens, selectedKey.code, {
                  partition: selectedKey.partition,
                  buildId: workspace?.build_id,
                })
                  .then((res) => setCausalProofDag(res.dag))
                  .catch((err) => captureShellError(err, "Load Causal Proof DAG"))
                  .finally(() => setDagLoading(false));
              }
              if (tab === "SLOTS_PREFS" && !preferencesOverview) {
                void loadPreferencesOverview(selectedKey?.code, selectedKey?.partition);
              }
            }}
            familyTrace={
              (guildOverview?.family_traces ?? []).find(
                (t) => t.family_code.toUpperCase() === (selectedDetail?.family_code ?? "").toUpperCase()
              ) ?? null
            }
            reanalyzingFamily={reanalyzingFamily}
            onReanalyzeFamily={(famCode, sliceId, partition) => void handleReanalyzeFamily(famCode, sliceId, partition)}
            onAskSteer={handleAskSteerFromSuperscript}
            onChangeMorphologyFilter={setMorphologyFilter}
            onChangeSearchQuery={setSearchQuery}
            onSelectFamily={(code, partition) => {
              const codeUp = code.toUpperCase();
              const visibleMatch = families.find((f) => f.family_code.toUpperCase() === codeUp);
              const nextKey = {
                code: visibleMatch?.family_code ?? codeUp,
                partition: visibleMatch?.variant_partition_key ?? partition,
              };
              pendingSelectRef.current = nextKey;
              setSelectedKey(nextKey);
              setCadSimError(null);
              if (!visibleMatch) {
                if (searchQuery.trim() !== "") {
                  setSearchQuery("");
                }
                if (morphologyFilter !== "ALL") {
                  setMorphologyFilter("ALL");
                }
              }
            }}
            onJumpToProvenance={(prov, label) => void handleJumpToProvenance(prov, label)}
            onDecodeModelCode={(params) => postDecodeFamilyModelCode(personaLens, params)}
            onEvaluateOemDuty={(params) => postEvaluateFamilyOemDuty(personaLens, params)}
            slotPreferencesContent={
              selectedDetail ? (
                <PreferencesAndHooksPanel
                  slotOnlyFamilyCode={selectedDetail.family_code}
                  materialPickOrderPreview={stageReadiness?.material_pick_order_preview ?? []}
                  overview={preferencesOverview}
                  loading={loadingPreferences}
                  canCuratePreferences={effectiveCanCuratePreferences}
                  onRefresh={(fam, part) => void loadPreferencesOverview(fam, part)}
                  onUpdateMaterialTier={async (params) => {
                    setErrorMessage(null);
                    try {
                      const res = await postUpdateMaterialCostTier(personaLens, params);
                      setToastMessage(`Updated material tier ${res.updated_tier.material_code}.`);
                      await loadPreferencesOverview(selectedDetail.family_code, selectedDetail.variant_partition_key);
                    } catch (err) {
                      captureShellError(err, "Update Material Cost Tier");
                    }
                  }}
                  onUpdateSlotPreference={async (params) => {
                    setErrorMessage(null);
                    try {
                      const res = await postUpdateSlotOptionPreference(personaLens, params);
                      setToastMessage(`Pinned ${res.updated_slot_preference.option_code_token} rank=${res.updated_slot_preference.cost_proxy_rank}.`);
                      await loadPreferencesOverview(params.familyCode, params.variantPartitionKey ?? "ROOT");
                    } catch (err) {
                      captureShellError(err, "Update Slot Option Preference");
                    }
                  }}
                  onEvaluateWhatIf={(payload) => postEvaluatePreferencesWhatIf(personaLens, payload)}
                />
              ) : null
            }
            crossSliceJoinsContent={
              <CrossSliceJoinLifecyclePanel
                defaultHostFamilyCode={selectedDetail?.family_code ?? selectedKey?.code ?? families[0]?.family_code ?? ""}
                compiledFamilyOptions={families.map((f) => ({
                  familyCode: f.family_code,
                  anchorId: `${f.family_code}_PRIMARY_ANCHOR`,
                  premiseSha256: selectedDetail?.family_code === f.family_code ? selectedDetail.morphology_ast.ast_sha256 : "",
                }))}
                hostAnchorHint={
                  selectedDetail
                    ? {
                        familyCode: selectedDetail.family_code,
                        anchorId: selectedDetail.morphology_ast.primary_provenance?.anchor_id ?? `${selectedDetail.family_code}_PRIMARY_ANCHOR`,
                        premiseSha256: selectedDetail.morphology_ast.primary_provenance?.premise_sha256 ?? selectedDetail.morphology_ast.ast_sha256,
                      }
                    : null
                }
                existingJoins={(guildOverview?.cross_slice_joins ?? []).map((edge) => ({
                  join_id: edge.edge_id,
                  host_family_code: edge.host_family_code,
                  target_family_code: edge.target_family_code,
                  status: edge.link_status,
                  link_mode: edge.link_mode,
                  physics_boundary_kind: edge.physics_boundary_kind,
                }))}
                dryRunResult={joinDryRunResult}
                canStewardCurate={effectiveCanCuratePreferences}
                canSafetyApprove={effectiveCanSafetyApprove}
                isBusy={joinBusy}
                onStartStepUpReauth={() => {
                  setStepUpActionLabel("Join Safety Verification");
                  setStepUpVerifyOpen(true);
                }}
                onDryRunJoin={(params) => {
                  setJoinBusy(true);
                  void postDryRunCrossSliceJoin(personaLens, {
                    hostFamilyCode: params.hostFamilyCode,
                    targetFamilyCode: params.targetFamilyCode,
                    linkMode: params.linkMode,
                    mountSlotLexorank: params.mountSlotLexorank,
                  })
                    .then((res) => setJoinDryRunResult(res.result))
                    .catch((err) => captureShellError(err, "Join Dry-Run"))
                    .finally(() => setJoinBusy(false));
                }}
                onProposeJoin={(params) => {
                  setJoinBusy(true);
                  void postProposeCrossSliceJoin(personaLens, params)
                    .then(() => {
                      setToastMessage(`Proposed cross-family join ${params.hostFamilyCode} -> ${params.targetFamilyCode}.`);
                      return fetchGuildStudioOverview(personaLens).then(setGuildOverview);
                    })
                    .catch((err) => captureShellError(err, "Propose Cross-Slice Join"))
                    .finally(() => setJoinBusy(false));
                }}
                onConfirmJoin={(hostFamilyCode, targetFamilyCode, linkMode) => {
                  setJoinBusy(true);
                  void postConfirmCrossSliceJoin(personaLens, { hostFamilyCode, targetFamilyCode, linkMode })
                    .then((res) => {
                      setGuildOverview(res.overview);
                      setToastMessage(`Confirmed cross-family join ${hostFamilyCode} -> ${targetFamilyCode}.`);
                    })
                    .catch((err) => captureShellError(err, "Confirm Cross-Slice Join"))
                    .finally(() => setJoinBusy(false));
                }}
                onRevokeJoin={(params) => {
                  setJoinBusy(true);
                  void postRevokeCrossSliceJoin(personaLens, params.joinId, {
                    reasonCode: params.reasonCode,
                    rationale: params.rationale,
                  })
                    .then(() => {
                      setToastMessage(`Proposed 2-Touch revocation for join ${params.joinId} (awaiting peer countersign).`);
                      return fetchGuildStudioOverview(personaLens).then(setGuildOverview);
                    })
                    .catch((err) => captureShellError(err, "Revoke Cross-Slice Join"))
                    .finally(() => setJoinBusy(false));
                }}
                onExecuteRevokeJoin={(params) => {
                  if (isStepUpAuthStale(authAgeSeconds)) {
                    setStepUpActionLabel("Execute Cross-Family Join Revocation");
                    setStepUpVerifyOpen(true);
                    return;
                  }
                  setJoinBusy(true);
                  void postExecuteCrossSliceJoinRevoke(personaLens, params.joinId, {
                    reasonCode: params.reasonCode,
                    rationale: params.rationale,
                  })
                    .then(() => {
                      setToastMessage(`Executed countersigned safety revocation for join ${params.joinId}.`);
                      return fetchGuildStudioOverview(personaLens).then(setGuildOverview);
                    })
                    .catch((err) => captureShellError(err, "Execute Cross-Slice Join Revoke"))
                    .finally(() => setJoinBusy(false));
                }}
              />
            }
            proofDagContent={
              <SupplyCausalProofDagPanel
                dag={causalProofDag}
                isLoading={dagLoading}
                onRefresh={() => {
                  if (!selectedKey) return;
                  setDagLoading(true);
                  void fetchFamilyCausalProofDag(personaLens, selectedKey.code, {
                    partition: selectedKey.partition,
                    buildId: workspace?.build_id,
                  })
                    .then((res) => setCausalProofDag(res.dag))
                    .catch((err) => captureShellError(err, "Load Causal Proof DAG"))
                    .finally(() => setDagLoading(false));
                }}
                onJumpToBbox={(target) => {
                  void handleJumpToProvenance(
                    {
                      artifact_id: target.artifactId,
                      filename: "",
                      page_number: target.pageNumber,
                      anchor_id: null,
                      bbox_bps: {
                        x0_bps: target.normBbox[0],
                        y0_bps: target.normBbox[1],
                        x1_bps: target.normBbox[2],
                        y1_bps: target.normBbox[3],
                      },
                      premise_sha256: "",
                    },
                    target.label
                  );
                }}
              />
            }
            cadSimulatorContent={
              <CadSimulatorSubPanel
                familyDetail={selectedDetail}
                cadSim={cadSimulation}
                simulating={cadSimBusy}
                errorMessage={cadSimError}
                onSimulateCad={(params) => {
                  setCadSimBusy(true);
                  setCadSimError(null);
                  void postSimulateCadAndPadTiler(personaLens, params)
                    .then(setCadSimulation)
                    .catch((err) => setCadSimError(err instanceof Error ? err.message : String(err)))
                    .finally(() => setCadSimBusy(false));
                }}
              />
            }
          />
        </div>
      ) : activeStage === 4 ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <ReleaseAndEpochSealPanel
            overview={releaseOverview}
            lastSealReceipt={lastSealReceipt}
            loading={loadingRelease}
            canStewardSeal={effectiveCanStewardSeal}
            canSafetyCosign={effectiveCanSafetyCosign}
            isStepUpStale={isStepUpAuthStale(authAgeSeconds)}
            onTriggerStepUpReauth={() => {
              setStepUpActionLabel("Safety Approver Epoch Sign-Off");
              setStepUpVerifyOpen(true);
            }}
            onJumpToStage={(st) => setActiveStage(st)}
            crucibleContent={
              <ClusterDClosureAndWarmRingPanel
                sectionFilter="CRUCIBLE_ONLY"
                overview={closureOverview}
                canStewardRollback={effectiveCanStewardSeal}
                canSafetyEmergencyBrake={effectiveCanSafetyCosign}
                currentPrincipalOid={currentPrincipalOid}
                onWarmRollback={async () => {}}
              />
            }
            canaryCausalContent={
              hasActiveEpoch ? (
                <ClusterDClosureAndWarmRingPanel
                  sectionFilter="CANARY_ONLY"
                  overview={closureOverview}
                  canStewardRollback={effectiveCanStewardSeal}
                  canSafetyEmergencyBrake={effectiveCanSafetyCosign}
                  currentPrincipalOid={currentPrincipalOid}
                  onWarmRollback={async () => {}}
                />
              ) : null
            }
            recallBlastRadiusReport={hasActiveEpoch ? recallBlastRadiusReport : null}
            recallPreviewPending={hasActiveEpoch && recallPreviewPending}
            recallAcknowledged={recallAcknowledged}
            onRecallAcknowledgementChange={setRecallAcknowledged}
            onRefreshRecallBlastRadius={() => {
              const buildId = workspace?.build_id;
              if (!buildId || !hasActiveEpoch) {
                return;
              }
              void fetchRecallBlastRadiusPreview(personaLens, buildId)
                .then((rep) => {
                  setRecallBlastRadiusReport(rep);
                  setRecallAcknowledged(false);
                  setRecallPreviewLoadedKey(recallPreviewKey);
                })
                .catch((err) => captureShellError(err, "Recall Blast Radius Preview"));
            }}
            onVerifyCandidateBuild={async () => {
              setErrorMessage(null);
              try {
                const rOv = await postVerifyCandidateBuild(personaLens);
                setReleaseOverview(rOv);
                setToastMessage(
                  rOv.linker_report.all_passed
                    ? `StaticCartridgeLinker C1..C8 + ${rOv.linker_report.total_drg_verified_states} verified DRG states PASS (₹0 LLM).`
                    : "Candidate build verification completed — review highlighted Check diagnostics."
                );
              } catch (err) {
                captureShellError(err, "Verify Candidate Build");
              }
            }}
            onQuarantineGraphicHolds={async () => {
              setErrorMessage(null);
              try {
                const res = await postQuarantineGraphicHolds(personaLens);
                setReleaseOverview(res.overview);
                setToastMessage(
                  `Quarantined ${res.quarantine_receipt.quarantined_families.length} graphic-only brochure(s) to Screen-2 Manual Hold · WORM #${res.quarantine_receipt.worm_event_id.slice(0, 8)}.`
                );
                await loadCompilerOverview(selectedKey?.code);
              } catch (err) {
                captureShellError(err, "Quarantine Graphic Holds");
              }
            }}
            onResolveGrammarConflict={async (ticketId) => {
              setErrorMessage(null);
              try {
                const res = await postResolveStewardGrammarConflict(personaLens, { ticketId });
                setReleaseOverview(res.overview);
                setToastMessage(
                  `Pinned governing primary grammar for ${res.resolved_receipt.family_code} · Ed25519 WORM #${res.resolved_receipt.worm_event_id.slice(0, 8)}.`
                );
                await loadCompilerOverview(selectedKey?.code);
              } catch (err) {
                captureShellError(err, "Resolve Grammar Conflict");
              }
            }}
            onCosignSafetyApprover={async () => {
              if (isStepUpAuthStale(authAgeSeconds)) {
                setStepUpActionLabel("Safety Approver Epoch Sign-Off");
                setStepUpVerifyOpen(true);
                return;
              }
              setErrorMessage(null);
              try {
                const res = await postCosignSafetyApprover(personaLens);
                setReleaseOverview(res.overview);
                setToastMessage(
                  `SAFETY_APPROVER co-signature recorded · Ed25519 WORM #${res.cosign_receipt.cosign.worm_event_id.slice(0, 8)}.`
                );
              } catch (err) {
                captureShellError(err, "Safety Approver Co-Sign");
              }
            }}
            onSealBaselineEpoch={async (params) => {
              setErrorMessage(null);
              try {
                const res = await postSealBaselineEpoch(personaLens, params);
                setLastSealReceipt(res.seal_receipt);
                setReleaseOverview(res.overview);
                setPostSealEpochCode(res.seal_receipt.epoch_code);
                notifyEpochUpdated(res.seal_receipt.epoch_code);
                setToastMessage(
                  `Sealed 5-Leaf Merkle Epoch ${res.seal_receipt.epoch_code} (${res.seal_receipt.promoted_family_count} families · ${res.seal_receipt.drg_verified_states} verified DRG states · CoW Draft #${res.seal_receipt.next_cow_build_id.slice(0, 8)})!`
                );
                await loadCompilerOverview(selectedKey?.code);
              } catch (err) {
                captureShellError(err, "Seal Baseline Epoch");
              }
            }}
            onRunAirlockedCanary={async (mode) => {
              setErrorMessage(null);
              try {
                const res = await postRunAirlockedCanary(personaLens, mode);
                setReleaseOverview(res.overview);
                setToastMessage(
                  `Airlocked Canary (${mode}) ${res.canary_receipt.gate_passed ? "PASSED" : "BLOCKED"} · Masked Holdout Δ=${res.canary_receipt.masked_holdout_delta_pct_str} · Safety Violations=${res.canary_receipt.candidate_safety_violations}.`
                );
              } catch (err) {
                captureShellError(err, "Run Airlocked Canary");
              }
            }}
            onPromoteCanaryEpoch={async (params) => {
              setErrorMessage(null);
              try {
                const res = await postPromoteCanaryEpoch(personaLens, params);
                setLastSealReceipt(res.seal_receipt);
                setReleaseOverview(res.overview);
                setPostSealEpochCode(res.seal_receipt.epoch_code);
                notifyEpochUpdated(res.seal_receipt.epoch_code);
                setToastMessage(
                  `Promoted Canary-Verified Epoch ${res.seal_receipt.epoch_code} (${res.promoted_dialect_synonym_count} ratified dialect aliases · Holdout Δ=${res.canary_receipt.masked_holdout_delta_pct_str})!`
                );
                await loadCompilerOverview(selectedKey?.code);
              } catch (err) {
                captureShellError(err, "Promote Canary Epoch");
              }
            }}
            onToggleFamilyHoldback={async ({ familyCode, holdBack }) => {
              setErrorMessage(null);
              try {
                const res = await postToggleFamilyHoldback(personaLens, {
                  familyCode,
                  holdBackToPriorEpoch: holdBack,
                });
                setReleaseOverview(res.overview);
                setToastMessage(
                  `Updated ${res.holdback_receipt.family_code} disposition -> ${res.holdback_receipt.disposition}.`
                );
              } catch (err) {
                captureShellError(err, "Toggle Family Holdback");
              }
            }}
          />
        </div>
      ) : activeStage === 5 ? (
        <Stage5LiveOpsPanel
          hasActiveEpoch={hasActiveEpoch}
          activeEpochCode={activeEpochCode}
          canStewardOperate={effectiveCanStewardSeal}
          canSafetyApprove={effectiveCanSafetyCosign}
          isStepUpStale={isStepUpAuthStale(authAgeSeconds)}
          compiledFamilyCodes={families.map((f) => f.family_code)}
          loadingGuild={loadingGuild}
          lastHotfixReceipt={lastHotfixReceipt}
          rebaseReceipts={guildOverview?.rebase_receipts ?? []}
          rebaseReceiptsList={rebaseReceiptsList}
          onGoToStage4={() => setActiveStage(4)}
          onOpenControlPlaneOps={() =>
            onNavigateToScreen?.("screen-4-ops-finops", { opsSection: "SAFETY_AUTONOMY" })
          }
          onTriggerStepUpReauth={() => {
            setStepUpActionLabel("Live Production Safeguard Verification");
            setStepUpVerifyOpen(true);
          }}
          onEmergencyHotfixFork={async ({ familyCode, divisor }) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel(`Emergency Hotfix Fork (${familyCode})`);
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            try {
              const res = await postEmergencySafetyHotfixFork(personaLens, {
                familyCode,
                testToMawpDivisor: divisor,
              });
              setLastHotfixReceipt(res.hotfix_receipt);
              setReleaseOverview(res.overview);
              notifyEpochUpdated(res.hotfix_receipt.hotfix_epoch_code);
              setToastMessage(
                `Emergency Safety Hotfix ${res.hotfix_receipt.hotfix_epoch_code} promoted in ${res.hotfix_receipt.completed_in_ms} ms!`
              );
              await loadCompilerOverview(selectedKey?.code);
            } catch (err) {
              captureShellError(err, "Emergency Safety Hotfix Fork");
            }
          }}
          onEmergencySafetyBrake={async ({ rationale }) => {
            const engageBrake = async (): Promise<void> => {
              setErrorMessage(null);
              try {
                const res = await postMutateSupplyEmergencyBrake(personaLens, {
                  engaged: true,
                  reasonCode: "LANE3_SAFETY_BRAKE",
                  rationale,
                });
                const refreshed = await fetchSupplyClosureOverview(personaLens);
                setClosureOverview(refreshed);
                setToastMessage(
                  `Emergency Safety Brake ${res.engaged ? "ENGAGED" : "CLEARED"} — audit event recorded.`
                );
              } catch (err) {
                captureShellError(err, "Emergency Safety Brake");
              }
            };
            if (isStepUpAuthStale(authAgeSeconds)) {
              // The brake the steward confirmed is engaged as soon as they have verified.
              const label = "Engage Emergency Safety Brake (Lane 3)";
              stepUpReplayRef.current = { label, armedAtMs: Date.now(), run: () => void engageBrake() };
              setStepUpActionLabel(label);
              setStepUpVerifyOpen(true);
              setToastMessage("Verify your identity to engage the Emergency Safety Brake. It is not engaged yet.");
              return;
            }
            await engageBrake();
          }}
          onBackfillGuildE2={handleBackfillGuild}
          onRunOverlayRebaseDrill={async () => {
            setErrorMessage(null);
            try {
              const buildId = workspace?.build_id ?? "active";
              const res = await fetchOverlayRebaseReceipts(personaLens, buildId);
              setRebaseReceiptsList(res.receipts);
              setToastMessage(`Loaded ${res.receipts.length} overlay rebase receipt(s) for build ${res.build_id}.`);
            } catch (err) {
              captureShellError(err, "Overlay Rebase Receipts");
            }
          }}
          warmRingContent={
            <ClusterDClosureAndWarmRingPanel
              sectionFilter="WARM_RING_ONLY"
              overview={closureOverview}
              canStewardRollback={effectiveCanStewardSeal}
              canSafetyEmergencyBrake={effectiveCanSafetyCosign}
              currentPrincipalOid={currentPrincipalOid}
              onWarmRollback={async (targetEpochId, emergencyBrake, lane2Action) => {
                if ((emergencyBrake || lane2Action === "COUNTERSIGN_AND_ROLLBACK") && isStepUpAuthStale(authAgeSeconds)) {
                  setStepUpActionLabel(`Confirm Warm-Ring Rollback (${targetEpochId})`);
                  setStepUpVerifyOpen(true);
                  return;
                }
                setErrorMessage(null);
                try {
                  const res = await postWarmRingRollback(personaLens, {
                    targetEpochId,
                    emergencySafetyBrake: emergencyBrake,
                    lane2Action,
                  });
                  const refreshed = await fetchSupplyClosureOverview(personaLens);
                  setClosureOverview(refreshed);
                  if (res.status === "PENDING_LANE2_ROLLBACK_COUNTERSIGN") {
                    setToastMessage(
                      `Staged Lane-2 rollback proposal for ${targetEpochId} — awaiting second Safety Approver confirmation.`
                    );
                  } else {
                    setToastMessage(
                      `Warm-ring rollback to ${targetEpochId} completed in ${res.elapsed_ms ?? 0} ms (activation_seq=${res.new_activation_seq ?? "—"})!`
                    );
                  }
                } catch (err) {
                  captureShellError(err, "Warm-Ring Rollback");
                }
              }}
            />
          }
          dialectEvolutionContent={
            <DialectAndGapInboxPanel
              overview={precedentOverview}
              loading={loadingPrecedents}
              canCuratePrecedents={effectiveCanCuratePreferences}
              onRunMiner={async () => {
                setErrorMessage(null);
                setLoadingPrecedents(true);
                try {
                  const res = await postRunDev55PrecedentMiner(personaLens);
                  setPrecedentOverview(res.overview);
                  setToastMessage(
                    `Mined ${res.mining_run.inspected_dev55_case_ids.length} DEV_55 cases (holdout_bytes_read=${res.mining_run.holdout_bytes_read}) · ${res.mining_run.staged_dialect_count} dialect aliases staged.`
                  );
                } catch (err) {
                  captureShellError(err, "DEV_55 Precedent Miner");
                } finally {
                  setLoadingPrecedents(false);
                }
              }}
              onReviewDialect={async ({ dialectCandidateId, decision }) => {
                setErrorMessage(null);
                try {
                  const res = await postReviewDialectCandidate(personaLens, { dialectCandidateId, decision });
                  setPrecedentOverview(res.overview);
                  setToastMessage(`Dialect candidate marked ${res.review_receipt.review_status}.`);
                } catch (err) {
                  captureShellError(err, "Review Dialect Candidate");
                }
              }}
              onResolveGapTicket={async ({ gapTicketId, disposition }) => {
                setErrorMessage(null);
                try {
                  const res = await postResolveBrochureGapTicket(personaLens, { gapTicketId, disposition });
                  setPrecedentOverview(res.overview);
                  setToastMessage(`Brochure-gap ticket classified as ${res.gap_receipt.resolution_disposition}.`);
                } catch (err) {
                  captureShellError(err, "Resolve Brochure-Gap Ticket");
                }
              }}
              onRebaseCoverPageShift={async (familyCode) => {
                setErrorMessage(null);
                try {
                  const resolvedFamily =
                    familyCode?.trim() || selectedKey?.code || families[0]?.family_code || "";
                  const res = await postRebaseShiftedAnchors(personaLens, { familyCode: resolvedFamily });
                  setPrecedentOverview(res.overview);
                  setToastMessage(
                    `Rebased ${res.rebase_report.rebased_anchor_count} ${res.rebase_report.family_code} anchors in ${res.rebase_report.elapsed_ms} ms (₹0 OCR).`
                  );
                } catch (err) {
                  captureShellError(err, "Rebase Shifted Anchors");
                }
              }}
            />
          }
        />
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="stage1-foundation-setup">
          {stage1Complete && (
            <div
              data-testid="stage1-complete-bar"
              style={{
                padding: "12px 18px",
                borderRadius: "12px",
                background: "#E8F8EE",
                border: "1px solid #BBF7D0",
                color: "#15803D",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "10px",
                fontSize: "13px",
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontWeight: 600 }}>
                <CheckCircleIcon size={15} />
                <span>Stage 1 Complete — Domain standards bound &amp; verified. Ready to compile brochures in Stage 2.</span>
              </span>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="stage1-continue-stage2-btn"
                onClick={() => setActiveStage(2)}
              >
                Continue to Stage 2 →
              </button>
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
            <div style={{ fontSize: "12.5px", color: "#424245" }}>
              Complete the 4 tenant-wide prerequisites below before compiling product brochures in Stage 2.
            </div>
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                data-testid="stage1-load-editable-tables-btn"
                onClick={() => void loadStage1PrimaryAndSecondary(true)}
              >
                Load Editable Pack &amp; Material Tables
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="open-what-if-sandbox-btn"
                onClick={() => {
                  setWhatIfDrawerOpen(true);
                  if (!preferencesOverview) {
                    void loadStage1PrimaryAndSecondary(true);
                  }
                }}
              >
                🧪 Test Rules (What-If Sandbox)
              </button>
            </div>
          </div>

          <SafetyAndStandardsPanel
          stage1Only={true}
          statutoryCertCount={stageReadiness?.statutory_cert_count}
          overview={safetyOverview}
          loading={loadingSafety}
          canSafetyApprove={effectiveCanSafetyApprove}
          canStewardAuthor={effectiveCanCuratePreferences}
          currentPrincipalOid={currentPrincipalOid}
          availableVerticalPacks={availableVerticalPacks}
          verticalPackBindings={verticalPackBindings}
          pendingPackProposals={pendingPackProposals}
          candidatePackDiff={closureOverview?.distillation_governance?.candidate_pack_diff ?? null}
          normativeDrafts={normativeDrafts}
          lastNormativeProofReceipt={lastNormativeProof}
          onRefresh={() => void loadStage1PrimaryAndSecondary(true)}
          onBindVerticalPackDualKey={async (params) => {
            setErrorMessage(null);
            try {
              await postBindVerticalPackDualKey(personaLens, params);
              setToastMessage(
                `Proposed 2-Touch Stratum-β pack binding ${params.packCode}@${params.packVersion} — awaiting peer co-signature.`
              );
              await loadStage1PrimaryAndSecondary(true);
            } catch (err) {
              captureShellError(err, "Propose Pack Binding");
            }
          }}
          onCountersignPackProposal={async (params) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel("Countersign Stratum-β Pack Binding");
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            try {
              await postCountersignSupplyGovernanceProposal(personaLens, params.proposalId, {
                expectedPremiseStateSha256: params.expectedPremiseStateSha256,
                countersignNote: "Peer verified premises and countersigned pack binding in 5B-Safety.",
              });
              setToastMessage("Countersigned and activated Stratum-β domain standards pack binding.");
              await Promise.all([loadStage1PrimaryAndSecondary(true), loadCompilerOverview(selectedKey?.code)]);
            } catch (err) {
              captureShellError(err, "Countersign Pack Binding");
            }
          }}
          onProveAndStageNormativeDraft={async (params) => {
            setErrorMessage(null);
            try {
              const res = await postProveAndStageNormativePackDraft(personaLens, params);
              setLastNormativeProof(res.proof_receipt);
              setToastMessage(
                `Symbolic Standards Prover passed and staged ${res.draft.vertical_slug}@${res.draft.target_pack_semver} for 2-Touch Safety seal.`
              );
              await Promise.all([
                loadStage1PrimaryAndSecondary(true),
                fetchSupplyClosureOverview(personaLens)
                  .then(setClosureOverview)
                  .catch((err: unknown) => {
                    reportUiDiagnosticError("5B.refreshClosureAfterStage", err, { quietConsoleOnly: true });
                  }),
              ]);
            } catch (err) {
              captureShellError(err, "Prove & Stage Standards Pack");
            }
          }}
          onImportNormativeReferenceSheet={async (params) => {
            setErrorMessage(null);
            try {
              const imported = await postImportNormativeReferenceSheet(personaLens, params);
              setToastMessage(
                `Linked [bbox] reference table rows from p.${imported.page_number} (sha256:${imported.source_anchor_sha256.slice(0, 10)}…).`
              );
              return imported;
            } catch (err) {
              captureShellError(err, "Import Reference Standards Sheet");
              return null;
            }
          }}
          onSealNormativeDraft={async (params) => {
            if (isStepUpAuthStale(authAgeSeconds)) {
              setStepUpActionLabel("Countersign & Seal Standards Pack Release");
              setStepUpVerifyOpen(true);
              return;
            }
            setErrorMessage(null);
            try {
              const res = await postSealNormativePackDraft(personaLens, params.draftId, {
                safety_relaxation_justification: params.safetyRelaxationJustification,
              });
              setToastMessage(
                `Sealed tenant-isolated standards release ${res.vertical_slug}@${res.pack_semver} (JCS ${res.pack_jcs_sha256.slice(0, 12)}… · WORM #${res.worm_event_id.slice(0, 8)})!`
              );
              await Promise.all([loadStage1PrimaryAndSecondary(true), loadCompilerOverview(selectedKey?.code)]);
            } catch (err) {
              captureShellError(err, "Seal Standards Pack Release");
            }
          }}
          onRatifyPacks={async (packCodes) => {
            setErrorMessage(null);
            try {
              const res = await postRatifySafetyPacks(personaLens, { packCodes });
              setToastMessage(
                `Ratified ${res.ratified_packs.length} Stratum-β standards packs · Ed25519 WORM #${res.worm_event_id.slice(0, 8)} · ${res.lowered_family_partitions} families lowered.`
              );
              await Promise.all([loadStage1PrimaryAndSecondary(false), loadCompilerOverview(selectedKey?.code)]);
            } catch (err) {
              captureShellError(err, "Ratify Standards Packs");
            }
          }}
          onPinDivisor={async (params) => {
            setErrorMessage(null);
            try {
              const res = await postPinHydrotestDivisor(personaLens, params);
              setToastMessage(
                `Pinned ${res.family_code} (${res.scope_tuple_key}) divisor ÷${res.pinned_divisor} → MAWP ${res.effective_mawp_bar_g ?? "—"} bar_g · WORM #${res.worm_event_id.slice(0, 8)}.`
              );
              await loadCompilerOverview(selectedKey?.code);
            } catch (err) {
              captureShellError(err, "Pin Hydrotest Divisor");
            }
          }}
          onResolveConflict={async (params) => {
            setErrorMessage(null);
            try {
              const res = await postResolveSafetyConflict(personaLens, params);
              setToastMessage(
                `Resolved ${res.family_code} conflict ticket · Ed25519 WORM #${res.worm_event_id.slice(0, 8)}.`
              );
              await loadCompilerOverview(selectedKey?.code);
              setDetailRefreshSeq((n) => n + 1);
            } catch (err) {
              captureShellError(err, "Resolve Safety Conflict");
            }
          }}
          onUpsertCertificate={async (params) => {
            setErrorMessage(null);
            try {
              const res = await postUpsertStatutoryCertificate(personaLens, params);
              setToastMessage(
                `Signed T1 statutory certificate (${res.blast_radius.impacted_families.length} families bound) · WORM #${res.worm_event_id.slice(0, 8)}.`
              );
              await Promise.all([loadStage1PrimaryAndSecondary(true), loadCompilerOverview(selectedKey?.code)]);
            } catch (err) {
              captureShellError(err, "Upsert Statutory Certificate");
            }
          }}
          onEvaluateWhatIf={(payload) => postEvaluateSafetyWhatIf(personaLens, payload)}
          onJumpToProvenance={(prov, label) => void handleJumpToProvenance(prov, label)}
        />

          <PreferencesAndHooksPanel
            stage1HouseOnly={true}
            materialPickOrderPreview={stageReadiness?.material_pick_order_preview ?? []}
            overview={preferencesOverview}
            loading={loadingPreferences}
            canCuratePreferences={effectiveCanCuratePreferences}
            onRefresh={(fam, part) => void loadPreferencesOverview(fam, part)}
            onUpdateMaterialTier={async (params) => {
              setErrorMessage(null);
              try {
                const res = await postUpdateMaterialCostTier(personaLens, params);
                setToastMessage(
                  `Pinned ${res.updated_tier.material_code} cost-proxy rank=${res.updated_tier.cost_proxy_rank} (${res.updated_tier.v2_material_multiplier_key}) · Ed25519 WORM #${res.worm_event_id.slice(0, 8)}.`
                );
                await Promise.all([
                  loadPreferencesOverview(
                    preferencesOverview?.selected_family_code,
                    preferencesOverview?.selected_partition
                  ),
                  loadCompilerOverview(selectedKey?.code),
                ]);
              } catch (err) {
                captureShellError(err, "Update Material Cost Tier");
              }
            }}
            onUpdateSlotPreference={async (params) => {
              setErrorMessage(null);
              try {
                const res = await postUpdateSlotOptionPreference(personaLens, params);
                setToastMessage(
                  `Pinned ${res.updated_slot_preference.family_code}.${res.updated_slot_preference.slot_id}.${res.updated_slot_preference.option_code_token} rank=${res.updated_slot_preference.cost_proxy_rank} · WORM #${res.worm_event_id.slice(0, 8)}.`
                );
                await loadPreferencesOverview(params.familyCode, params.variantPartitionKey ?? "ROOT");
              } catch (err) {
                captureShellError(err, "Update Slot Option Preference");
              }
            }}
            onEvaluateWhatIf={(payload) => postEvaluatePreferencesWhatIf(personaLens, payload)}
          />

          <StationeryReadinessCard
            stageReadiness={stageReadiness}
            onOpenStationeryModal={() => setStationeryModalOpen(true)}
          />
        </div>
      )}

      <UnifiedWhatIfSandboxDrawer
        open={whatIfDrawerOpen}
        compiledFamilyCount={workspace?.compiled_family_count ?? 0}
        defaultFamilyCode={selectedKey?.code ?? families[0]?.family_code ?? ""}
        safetyOverview={safetyOverview}
        preferencesOverview={preferencesOverview}
        onClose={() => setWhatIfDrawerOpen(false)}
        onEvaluateSafetyWhatIf={(payload) => postEvaluateSafetyWhatIf(personaLens, payload)}
        onEvaluatePreferencesWhatIf={(payload) => postEvaluatePreferencesWhatIf(personaLens, payload)}
      />

      {stationeryModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Corporate Stationery and Check C8 Studio"
          class="ap-sheet-backdrop"
          data-testid="stationery-studio-modal"
          onClick={() => setStationeryModalOpen(false)}
          style={{ zIndex: 88 }}
        >
          <div class="ap-ql-sheet" onClick={(e) => e.stopPropagation()} style={{ padding: "20px", overflowY: "auto", background: "#F5F5F7" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
              <strong>Corporate Stationery &amp; Check C8 Preview</strong>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setStationeryModalOpen(false)}>
                Close
              </button>
            </div>
            <StationeryStudioPanel
              personaLens={personaLens}
              canCurateTemplates={canCurateTemplates}
              canSafetyApprove={canSafetyApprove}
              apiActions={defaultStationeryStudioApiActions}
            />
          </div>
        </div>
      )}

      {/* 94vh Apple Quick Look Modal for Clickable `[bbox]` PDF Source Jump */}
      {quickLookManifest && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="300-DPI Brochure Source Box Preview"
          class="ap-sheet-backdrop"
          data-testid="compiler-bbox-quicklook-modal"
          onClick={() => {
            setQuickLookManifest(null);
            setQuickLookFocus(null);
          }}
          style={{ zIndex: 90 }}
        >
          <div class="ap-ql-sheet" onClick={(e) => e.stopPropagation()}>
            <BpsCanvasViewport
              key={`${quickLookManifest.artifact_id}:${quickLookFocus?.unit_index ?? 1}`}
              manifest={quickLookManifest}
              personaLens={personaLens}
              focusTarget={quickLookFocus}
              sharedBitmapPool={sharedBitmapPoolRef.current}
              onCloseStudio={() => {
                setQuickLookManifest(null);
                setQuickLookFocus(null);
              }}
            />
          </div>
        </div>
      )}

      <SupplyAdvisoryCopilotDrawer
        isOpen={advisoryOpen}
        activeFamilyCode={selectedKey?.code ?? families[0]?.family_code ?? ""}
        expectedFamilyEpoch={(() => {
          const digits = releaseOverview?.active_epoch?.epoch_code.replace(/\D+/g, "") ?? "";
          const parsed = digits ? Number.parseInt(digits, 10) : Number.NaN;
          return Number.isFinite(parsed) ? parsed : null;
        })()}
        personaLens={personaLens}
        isSubmitting={advisoryBusy}
        response={advisoryResponse}
        onClose={() => setAdvisoryOpen(false)}
        onAskAdvisory={(params) => {
          setAdvisoryBusy(true);
          const digits = releaseOverview?.active_epoch?.epoch_code.replace(/\D+/g, "") ?? "";
          const parsedEpoch = digits ? Number.parseInt(digits, 10) : Number.NaN;
          void postAskSupplyAdvisory(personaLens, {
            familyCode: params.familyCode,
            questionText: params.questionText,
            advisoryMode: params.advisoryMode,
            expectedFamilyEpoch: Number.isFinite(parsedEpoch) ? parsedEpoch : null,
            includeCriticVerification: params.includeCriticVerification,
          })
            .then((res) => setAdvisoryResponse(res.advisory))
            .catch((err) => captureShellError(err, "Supply Advisory Copilot"))
            .finally(() => setAdvisoryBusy(false));
        }}
        onJumpToBbox={(target) => {
          void handleJumpToProvenance(
            {
              artifact_id: target.artifactId,
              filename: "",
              page_number: target.pageNumber,
              anchor_id: null,
              bbox_bps: { x0_bps: 0, y0_bps: 0, x1_bps: 10000, y1_bps: 10000 },
              premise_sha256: "",
            },
            target.label
          );
        }}
      />

      <GlossaryModal
        open={glossaryOpen}
        onClose={() => setGlossaryOpen(false)}
        initialFilter="COMPILER_AND_GRAMMAR"
      />

      <StepUpVerifySheet
        open={stepUpVerifyOpen}
        authAgeSeconds={authAgeSeconds}
        pendingActionLabel={stepUpActionLabel}
        onConfirmVerify={() => {
          setStepUpVerifyOpen(false);
          onRequestStepUpReauth?.();
        }}
        onCancel={() => {
          stepUpReplayRef.current = null;
          setStepUpVerifyOpen(false);
          setStepUpActionLabel(null);
        }}
      />
    </div>
  );
}

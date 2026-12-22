/**
 * Unified Apple HIG `Control Plane` Shell (`web/src/screens/control_plane/ControlPlaneShell.tsx` — `FR-01`, `FR-02`, `FR-04`).
 *
 * Separates `Operations` and `Spend` cleanly behind an Apple `.ap-seg` segmented control:
 * - Lazy network hygiene: `<= 3` GETs on open per segment (`0` admin migration table fetches).
 * - Contextual `<= 900s` Step-Up UX: amber `Step-Up Needed (>15m)` status pill + automatic
 *   `StepUpVerifySheet` (**"Verify Identity to Continue"**) before high-privilege mutations.
 * - Zero `.glassbox-card`, zero Web Storage, zero raw HTML, zero developer clutter.
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  ApiHttpError,
  extractApiErrorCode,
  fetchGovernanceWormPins,
} from "../../api/client";
import {
  fetchSupplyClosureOverview,
  postCalibrateSupplyFinops,
  postFinOpsEnvelopeTopUp,
  postKeyringTransition,
  postMutateSupplyEmergencyBrake,
} from "../../api/closureApi";
import {
  fetchDemandControlRoomOverview,
  postMutateDemandKillSwitch,
} from "../../api/demandGovernanceApi";
import { fetchDemandRecallRadar } from "../../api/demandRfqApi";
import {
  downloadSyncDaemonCliKit,
  fetchCaseFinOpsExtensions,
  fetchCorporateDirectoryUsers,
  fetchDiagnosticsAuditStrip,
  fetchEngineerRoutingRoster,
  fetchOpsPulseSummary,
  fetchQueueRoutingPolicy,
  fetchSyncDaemonDeadLetters,
  fetchSyncDaemonRuns,
  fetchSyncDaemons,
  fetchTenantAccessRoster,
  fetchWall4BudgetPartition,
  postCountersignUserAccessProposal,
  postExtendCaseFinOpsCap,
  postGrantTenantUserRole,
  postLegalHoldOfflineVerify,
  postMutateSyncDaemonStatus,
  postRegisterSyncDaemon,
  postResolveSyncDaemonDeadLetter,
  postRevokeSyncDaemon,
  postRevokeTenantUserAccess,
  putEngineerRosterEntry,
  putQueueRoutingPolicy,
  putWall4BudgetPartition,
  type CaseFinOpsExtensionDto,
  type CaseFinOpsExtensionRequestDto,
  type DiagnosticsAuditStripDto,
  type EngineerRosterEntryDto,
  type OfflineVerifyLedgerDto,
  type OpsPulseSummaryDto,
  type QueueRoutingPolicyDto,
  type SyncDaemonDeadLetterDto,
  type SyncDaemonRecordDto,
  type SyncDaemonRunDto,
  type Wall4BudgetPartitionDto,
} from "../../api/opsApi";
import { isStepUpAuthStale } from "../../auth/pkceOidcClient";
import { LockIcon } from "../../components/AppleIcons";
import { broadcastSafetyRevocationSeq } from "../../observability/traceContext";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type {
  DirectoryUserCandidateDto,
  FinOpsSummaryPayload,
  GovernanceWormPinsPayload,
  PersonaLensSelection,
  PrincipalProfilePayload,
  SupplyClosureOverviewDto,
  TenantAccessRosterOverviewDto,
} from "../../types/api";
import type {
  DemandControlRoomOverviewResponseDto,
  RecallRadarItemDto,
} from "../../types/demandGlassbox";
import {
  ControlPlaneOperationsView,
  type OperationsSectionId,
} from "./ControlPlaneOperationsView";
import { ControlPlaneSpendView } from "./ControlPlaneSpendView";
import { SigningKeysSheet } from "./SigningKeysSheet";
import { StepUpStatusPill, StepUpVerifySheet } from "./StepUpVerifySheet";

export type ControlPlaneSegmentId = "OPERATIONS" | "SPEND";

export interface ControlPlaneShellProps {
  readonly personaLens: PersonaLensSelection;
  readonly principal: PrincipalProfilePayload | null;
  readonly canGovernControlPlane: boolean;
  readonly initialOpsSection?: OperationsSectionId;
  readonly finopsData: FinOpsSummaryPayload | null;
  readonly initialWormPinsData: GovernanceWormPinsPayload | null;
  readonly onRequestStepUpReauth: () => void;
  readonly onOpenQuoteRevision: (quoteCaseUuid: string, revisionLabel: string) => void;
}

export function ControlPlaneShell(props: ControlPlaneShellProps) {
  const {
    personaLens,
    principal,
    canGovernControlPlane,
    initialOpsSection,
    finopsData,
    initialWormPinsData,
    onRequestStepUpReauth,
    onOpenQuoteRevision,
  } = props;

  const [segment, setSegment] = useState<ControlPlaneSegmentId>("OPERATIONS");
  const [opsSection, setOpsSection] = useState<OperationsSectionId>(
    initialOpsSection ?? "TEAM_ROUTING"
  );

  useEffect(() => {
    if (initialOpsSection) {
      setSegment("OPERATIONS");
      setOpsSection(initialOpsSection);
    }
  }, [initialOpsSection]);

  // Shared async status & step-up sheet state
  // A count, not a flag: a section loader that finishes must not re-enable the buttons while
  // a governed change started elsewhere is still being saved.
  const [busyCount, setBusyCount] = useState(0);
  const busy = busyCount > 0;
  const setBusy = (flag: boolean): void =>
    setBusyCount((count) => (flag ? count + 1 : Math.max(0, count - 1)));
  // Read by the step-up guard, including when it is replayed from an older render's closure.
  const authAgeSecondsRef = useRef<number | null | undefined>(undefined);
  authAgeSecondsRef.current = principal?.auth_age_seconds;
  // Latest audit-timeline request; older responses are ignored.
  const wormRequestSeqRef = useRef(0);
  const wormSearchDebounceRef = useRef<number | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [stepUpSheetOpen, setStepUpSheetOpen] = useState(false);
  const [pendingStepUpActionLabel, setPendingStepUpActionLabel] = useState<string | null>(null);
  const [signingKeysOpen, setSigningKeysOpen] = useState(false);

  // Lazy-hydrated Operations state
  const [pulse, setPulse] = useState<OpsPulseSummaryDto | null>(null);
  const [accessRoster, setAccessRoster] = useState<TenantAccessRosterOverviewDto | null>(null);
  const [routingRoster, setRoutingRoster] = useState<readonly EngineerRosterEntryDto[]>([]);
  const [routingPolicy, setRoutingPolicy] = useState<QueueRoutingPolicyDto | null>(null);
  const [directoryCandidates, setDirectoryCandidates] = useState<readonly DirectoryUserCandidateDto[]>([]);
  const [directoryBrowseCandidates, setDirectoryBrowseCandidates] = useState<
    readonly DirectoryUserCandidateDto[]
  >([]);
  const [directorySearching, setDirectorySearching] = useState(false);
  const [directoryError, setDirectoryError] = useState<string | null>(null);
  const [grantSuccessSeq, setGrantSuccessSeq] = useState(0);
  const dirSearchSeqRef = useRef(0);
  const dirSearchTimerRef = useRef<number | null>(null);
  const lastDirQueryRef = useRef("");
  const pendingAfterStepUpRef = useRef<(() => void) | null>(null);
  const stepUpAwaitingRef = useRef(false);
  const prevAuthAgeRef = useRef<number | null>(principal?.auth_age_seconds ?? null);

  const [daemons, setDaemons] = useState<readonly SyncDaemonRecordDto[]>([]);
  const [deadLetters, setDeadLetters] = useState<readonly SyncDaemonDeadLetterDto[]>([]);
  const [selectedFolderRuns, setSelectedFolderRuns] = useState<{
    readonly daemonId: string;
    readonly daemonName: string;
    readonly runs: readonly SyncDaemonRunDto[];
  } | null>(null);

  const [closureOverview, setClosureOverview] = useState<SupplyClosureOverviewDto | null>(null);
  const [demandOverview, setDemandOverview] = useState<DemandControlRoomOverviewResponseDto | null>(null);
  const [recallWindowDays, setRecallWindowDays] = useState(120);
  const [recallItems, setRecallItems] = useState<readonly RecallRadarItemDto[]>([]);

  const [wormAudit, setWormAudit] = useState<GovernanceWormPinsPayload | null>(initialWormPinsData);
  const [wormEventFilter, setWormEventFilter] = useState("ALL");
  const [wormSearch, setWormSearch] = useState("");
  const [wormLoading, setWormLoading] = useState(false);
  const [offlineVerify, setOfflineVerify] = useState<OfflineVerifyLedgerDto | null>(null);
  const [diagAudit, setDiagAudit] = useState<DiagnosticsAuditStripDto | null>(null);

  // Lazy-hydrated Spend state
  const [wall4Partition, setWall4Partition] = useState<Wall4BudgetPartitionDto | null>(null);
  const [caseExtensions, setCaseExtensions] = useState<readonly CaseFinOpsExtensionDto[]>([]);
  const [caseRequests, setCaseRequests] = useState<readonly CaseFinOpsExtensionRequestDto[]>([]);

  function captureQuietOrSurfaceError(scope: string, err: unknown): void {
    if (err instanceof ApiHttpError) {
      if (err.status === 403 || err.status === 404) {
        reportUiDiagnosticError(scope, err, { quietConsoleOnly: true });
        return;
      }
      const code = extractApiErrorCode(err.detailPayload);
      if (
        err.status === 401 &&
        (code === "STEP_UP_REAUTH_REQUIRED" ||
          code === "GRAPH_DELEGATED_TOKEN_REQUIRED" ||
          err.detail.includes("STEP_UP_REAUTH_REQUIRED") ||
          err.detail.includes("GRAPH_DELEGATED_TOKEN_REQUIRED"))
      ) {
        if (
          code === "GRAPH_DELEGATED_TOKEN_REQUIRED" ||
          err.detail.includes("GRAPH_DELEGATED_TOKEN_REQUIRED")
        ) {
          setPendingStepUpActionLabel("Search Corporate Directory");
        }
        setStepUpSheetOpen(true);
        return;
      }
    }
    const msg = reportUiDiagnosticError(scope, err);
    setErrorMessage(msg);
  }

  async function runWithStepUpGuardAsync(
    actionLabel: string,
    fn: () => Promise<void>,
    options?: {
      readonly maxAllowedAgeSeconds?: number | null;
      readonly onStepUpNeeded?: () => void;
      readonly onErrorMessage?: (msg: string) => void;
    }
  ): Promise<boolean> {
    const maxAllowedAgeSeconds =
      options?.maxAllowedAgeSeconds !== undefined ? options.maxAllowedAgeSeconds : 900;
    // After the user verifies their identity the action they confirmed is run again. Without
    // this an action started with a stale sign-in was dropped after the verification.
    const armReplayAfterStepUp = (): void => {
      if (options?.onStepUpNeeded) {
        options.onStepUpNeeded();
        return;
      }
      pendingAfterStepUpRef.current = () => {
        void runWithStepUpGuardAsync(actionLabel, fn, options);
      };
    };
    if (
      maxAllowedAgeSeconds !== null &&
      isStepUpAuthStale(authAgeSecondsRef.current, maxAllowedAgeSeconds)
    ) {
      armReplayAfterStepUp();
      setPendingStepUpActionLabel(actionLabel);
      setStepUpSheetOpen(true);
      return false;
    }
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      await fn();
      return true;
    } catch (err: unknown) {
      if (err instanceof ApiHttpError) {
        const code = extractApiErrorCode(err.detailPayload);
        if (
          err.status === 401 &&
          (code === "STEP_UP_REAUTH_REQUIRED" || err.detail.includes("STEP_UP_REAUTH_REQUIRED"))
        ) {
          armReplayAfterStepUp();
          setPendingStepUpActionLabel(actionLabel);
          setStepUpSheetOpen(true);
          return false;
        }
      }
      const msg = reportUiDiagnosticError(`ControlPlane.${actionLabel}`, err);
      setErrorMessage(msg);
      options?.onErrorMessage?.(msg);
      return false;
    } finally {
      setBusy(false);
    }
  }

  function runWithStepUpGuard(
    actionLabel: string,
    fn: () => Promise<void>,
    maxAllowedAgeSeconds: number | null = 900
  ): void {
    void runWithStepUpGuardAsync(actionLabel, fn, { maxAllowedAgeSeconds });
  }

  // Lazy Operations Loaders (`<= 3` GETs on initial open!)
  async function loadOperationsTeamAndPulse(): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    try {
      const [pulseRes, accessRes, rosterRes] = await Promise.all([
        fetchOpsPulseSummary(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.pulse", err);
          return null;
        }),
        fetchTenantAccessRoster(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.accessRoster", err);
          return null;
        }),
        fetchEngineerRoutingRoster(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.routingRoster", err);
          return { roster: [] as readonly EngineerRosterEntryDto[] };
        }),
      ]);
      if (pulseRes?.pulse) {
        setPulse(pulseRes.pulse);
      }
      if (accessRes) {
        setAccessRoster(accessRes);
      }
      setRoutingRoster(rosterRes.roster);
    } finally {
      setBusy(false);
    }
  }

  async function loadWatchedFoldersSection(): Promise<void> {
    setBusy(true);
    try {
      const [dRes, dlRes] = await Promise.all([
        fetchSyncDaemons(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.daemons", err);
          return { daemons: [] as readonly SyncDaemonRecordDto[] };
        }),
        fetchSyncDaemonDeadLetters(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.deadLetters", err);
          return { dead_letters: [] as readonly SyncDaemonDeadLetterDto[] };
        }),
      ]);
      setDaemons(dRes.daemons);
      setDeadLetters(dlRes.dead_letters);
    } finally {
      setBusy(false);
    }
  }

  async function loadSafetyAutonomySection(): Promise<void> {
    setBusy(true);
    try {
      const [clRes, dmRes, rcRes] = await Promise.all([
        fetchSupplyClosureOverview(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.closureOverview", err);
          return null;
        }),
        fetchDemandControlRoomOverview(personaLens, { recentAuditLimit: 10 }).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.demandOverview", err);
          return null;
        }),
        fetchDemandRecallRadar(personaLens, { windowDays: 120 }).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.recallRadar", err);
          return null;
        }),
      ]);
      if (clRes) {
        setClosureOverview(clRes);
      }
      if (dmRes?.data) {
        setDemandOverview(dmRes.data);
      }
      if (rcRes?.data) {
        setRecallWindowDays(rcRes.data.window_days ?? 120);
        setRecallItems(rcRes.data.items);
      }
    } finally {
      setBusy(false);
    }
  }

  async function loadActivityComplianceSection(filterType = wormEventFilter, query = wormSearch): Promise<void> {
    const requestSeq = ++wormRequestSeqRef.current;
    setWormLoading(true);
    try {
      const [wormRes, diagRes] = await Promise.all([
        fetchGovernanceWormPins(personaLens, {
          limit: 50,
          offset: 0,
          eventType: filterType,
          q: query.trim(),
        }).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.wormPins", err);
          return null;
        }),
        canGovernControlPlane
          ? fetchDiagnosticsAuditStrip(personaLens, 25).catch((err: unknown) => {
              captureQuietOrSurfaceError("ControlPlane.diagnosticsAudit", err);
              return null;
            })
          : Promise.resolve(null),
      ]);
      if (requestSeq !== wormRequestSeqRef.current) {
        return;
      }
      if (wormRes) {
        setWormAudit(wormRes);
      }
      if (diagRes) {
        setDiagAudit(diagRes);
      }
    } finally {
      if (requestSeq === wormRequestSeqRef.current) {
        setWormLoading(false);
      }
    }
  }

  // Lazy Spend Loader (`<= 3` GETs on Spend open!)
  async function loadSpendSegment(): Promise<void> {
    setBusy(true);
    setErrorMessage(null);
    try {
      const [partRes, extRes, clRes] = await Promise.all([
        fetchWall4BudgetPartition(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.wall4Partition", err);
          return null;
        }),
        fetchCaseFinOpsExtensions(personaLens).catch((err: unknown) => {
          captureQuietOrSurfaceError("ControlPlane.caseExtensions", err);
          return {
            extensions: [] as readonly CaseFinOpsExtensionDto[],
            requests: [] as readonly CaseFinOpsExtensionRequestDto[],
          };
        }),
        closureOverview
          ? Promise.resolve(closureOverview)
          : fetchSupplyClosureOverview(personaLens).catch((err: unknown) => {
              captureQuietOrSurfaceError("ControlPlane.spendClosure", err);
              return null;
            }),
      ]);
      if (partRes?.partition) {
        setWall4Partition(partRes.partition);
      }
      setCaseExtensions(extRes.extensions);
      setCaseRequests(extRes.requests);
      if (clRes) {
        setClosureOverview(clRes);
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (segment === "OPERATIONS") {
      if (opsSection === "TEAM_ROUTING") {
        void loadOperationsTeamAndPulse();
      } else if (opsSection === "WATCHED_FOLDERS") {
        void loadWatchedFoldersSection();
      } else if (opsSection === "SAFETY_AUTONOMY") {
        void loadSafetyAutonomySection();
      } else if (opsSection === "ACTIVITY_COMPLIANCE") {
        void loadActivityComplianceSection();
      }
    } else {
      void loadSpendSegment();
    }
  }, [personaLens, segment, opsSection]);

  useEffect(() => {
    const nextAge = principal?.auth_age_seconds ?? null;
    const prevAge = prevAuthAgeRef.current;
    prevAuthAgeRef.current = nextAge;
    if (!stepUpAwaitingRef.current) {
      return;
    }
    const refreshed =
      typeof nextAge === "number" &&
      nextAge <= 900 &&
      (prevAge === null || nextAge <= prevAge || nextAge <= 120);
    if (refreshed) {
      stepUpAwaitingRef.current = false;
      const pending = pendingAfterStepUpRef.current;
      pendingAfterStepUpRef.current = null;
      if (pending) {
        pending();
      }
    }
  }, [principal]);

  useEffect(() => {
    return () => {
      if (dirSearchTimerRef.current !== null) {
        window.clearTimeout(dirSearchTimerRef.current);
      }
    };
  }, []);

  function filterDirectoryBrowseLocal(
    source: readonly DirectoryUserCandidateDto[],
    needle: string
  ): readonly DirectoryUserCandidateDto[] {
    const low = needle.trim().toLowerCase();
    if (!low) {
      return source;
    }
    return source.filter(
      (c) =>
        c.display_name.toLowerCase().includes(low) ||
        (c.mail ?? "").toLowerCase().includes(low) ||
        c.upn.toLowerCase().includes(low)
    );
  }

  function handleDirectorySearch(query: string, opts?: { readonly forceRefresh?: boolean }): void {
    const trimmed = query.trim();
    lastDirQueryRef.current = query;
    const seq = ++dirSearchSeqRef.current;
    if (dirSearchTimerRef.current !== null) {
      window.clearTimeout(dirSearchTimerRef.current);
      dirSearchTimerRef.current = null;
    }
    setDirectoryError(null);

    const handleSearchErr = (err: unknown): void => {
      if (dirSearchSeqRef.current !== seq) {
        return;
      }
      if (err instanceof ApiHttpError) {
        const code = extractApiErrorCode(err.detailPayload);
        if (
          err.status === 401 &&
          (code === "GRAPH_DELEGATED_TOKEN_REQUIRED" ||
            err.detail.includes("GRAPH_DELEGATED_TOKEN_REQUIRED"))
        ) {
          pendingAfterStepUpRef.current = () =>
            handleDirectorySearch(lastDirQueryRef.current, { forceRefresh: true });
          setPendingStepUpActionLabel("Search Corporate Directory");
          setStepUpSheetOpen(true);
          return;
        }
      }
      const msg = reportUiDiagnosticError("ControlPlane.directorySearch", err);
      setDirectoryError(msg);
      setErrorMessage(msg);
    };

    if (trimmed.length === 0) {
      if (!opts?.forceRefresh && directoryBrowseCandidates.length > 0) {
        setDirectoryCandidates(directoryBrowseCandidates);
        setDirectorySearching(false);
        return;
      }
      setDirectorySearching(true);
      void fetchCorporateDirectoryUsers(personaLens, "", 25)
        .then((res) => {
          if (dirSearchSeqRef.current !== seq) {
            return;
          }
          setDirectoryBrowseCandidates(res.candidates);
          setDirectoryCandidates(res.candidates);
        })
        .catch(handleSearchErr)
        .finally(() => {
          if (dirSearchSeqRef.current === seq) {
            setDirectorySearching(false);
          }
        });
      return;
    }

    if (trimmed.length === 1) {
      setDirectoryCandidates(filterDirectoryBrowseLocal(directoryBrowseCandidates, trimmed));
      setDirectorySearching(false);
      return;
    }

    if (directoryBrowseCandidates.length > 0) {
      setDirectoryCandidates(filterDirectoryBrowseLocal(directoryBrowseCandidates, trimmed));
    }
    setDirectorySearching(true);
    dirSearchTimerRef.current = window.setTimeout(() => {
      void fetchCorporateDirectoryUsers(personaLens, trimmed, 25)
        .then((res) => {
          if (dirSearchSeqRef.current !== seq) {
            return;
          }
          setDirectoryCandidates(res.candidates);
        })
        .catch(handleSearchErr)
        .finally(() => {
          if (dirSearchSeqRef.current === seq) {
            setDirectorySearching(false);
          }
        });
    }, 320);
  }

  function handleRefreshActiveView(): void {
    setStatusMessage(null);
    setErrorMessage(null);
    if (segment === "SPEND") {
      void loadSpendSegment();
    } else if (opsSection === "WATCHED_FOLDERS") {
      void loadWatchedFoldersSection();
    } else if (opsSection === "SAFETY_AUTONOMY") {
      void loadSafetyAutonomySection();
    } else if (opsSection === "ACTIVITY_COMPLIANCE") {
      void loadActivityComplianceSection();
    } else {
      void loadOperationsTeamAndPulse();
    }
  }

  const fallbackSigners = closureOverview?.two_key_peer_signers ?? [];
  const fallbackStewards = fallbackSigners.filter((s) => s.roles.includes("CATALOG_STEWARD")).length;
  const fallbackSafety = fallbackSigners.filter((s) => s.roles.includes("SAFETY_APPROVER")).length;

  return (
    <div
      data-testid="control-plane-shell"
      style={{ display: "flex", flexDirection: "column", gap: "22px" }}
    >
      {/* Top Apple Control Plane Header + Segmented Switcher */}
      <div
        data-testid="platform-ops-control-room-shell"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "14px",
        }}
      >
        <div>
          <h1
            style={{
              margin: 0,
              fontSize: "22px",
              fontWeight: 600,
              letterSpacing: "-0.02em",
              color: "#1D1D1F",
            }}
          >
            Control Plane
          </h1>
          <p style={{ margin: "4px 0 0 0", fontSize: "13px", color: "#6E6E73" }}>
            Manage team access, enquiry dispatch, operational safety holds, and monthly cloud spend.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <StepUpStatusPill
            authAgeSeconds={principal?.auth_age_seconds}
            onRequestVerify={() => {
              setPendingStepUpActionLabel(null);
              setStepUpSheetOpen(true);
            }}
          />

          {!canGovernControlPlane && (
            <span
              data-testid="control-plane-readonly-pill"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "5px",
                fontSize: "12px",
                color: "#6E6E73",
                background: "#FFFFFF",
                border: "1px solid rgba(0,0,0,0.08)",
                borderRadius: "999px",
                padding: "5px 11px",
              }}
            >
              <LockIcon size={12} />
              <span>Read-Only</span>
            </span>
          )}

          <div class="ap-seg" role="tablist" aria-label="Control Plane Mode" data-testid="control-plane-segment-bar">
            <button
              type="button"
              role="tab"
              aria-selected={segment === "OPERATIONS"}
              data-testid="control-plane-seg-operations"
              class={`ap-seg-btn${segment === "OPERATIONS" ? " active" : ""}`}
              onClick={() => setSegment("OPERATIONS")}
            >
              Operations
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={segment === "SPEND"}
              data-testid="control-plane-seg-spend"
              class={`ap-seg-btn${segment === "SPEND" ? " active" : ""}`}
              onClick={() => setSegment("SPEND")}
            >
              Spend
            </button>
          </div>

          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            disabled={busy}
            onClick={handleRefreshActiveView}
          >
            {busy ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      {errorMessage && (
        <div
          role="alert"
          data-testid="screen4-action-error-banner"
          class="ap-card"
          style={{
            padding: "12px 16px",
            background: "#FEF2F2",
            borderColor: "#FCA5A5",
            color: "#B91C1C",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "10px",
            flexWrap: "wrap",
          }}
        >
          <span>{errorMessage}</span>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => setErrorMessage(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {statusMessage && (
        <div
          role="status"
          class="ap-card"
          style={{
            padding: "12px 16px",
            background: "#E8F8EE",
            borderColor: "#BBF7D0",
            color: "#15803D",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "10px",
          }}
        >
          <span>{statusMessage}</span>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => setStatusMessage(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {segment === "OPERATIONS" ? (
        <ControlPlaneOperationsView
          activeSection={opsSection}
          onSelectSection={setOpsSection}
          canGovernOps={canGovernControlPlane}
          canPauseCatalogCompilation={
            canGovernControlPlane ||
            Boolean(principal?.effective_permissions.includes("RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE"))
          }
          currentPrincipalOid={principal?.entra_oid ?? ""}
          busy={busy}
          pulse={pulse}
          accessRoster={accessRoster}
          fallbackPeerSigners={fallbackSigners}
          fallbackStewardCount={fallbackStewards}
          fallbackSafetyCount={fallbackSafety}
          fallbackTwoKeyHealthy={fallbackStewards >= 2 && fallbackSafety >= 2}
          routingRoster={routingRoster}
          queueLimits={routingPolicy}
          directoryCandidates={directoryCandidates}
          directorySearching={directorySearching}
          directoryError={directoryError}
          grantSuccessSeq={grantSuccessSeq}
          onSearchDirectory={handleDirectorySearch}
          onGrantUserRole={async (params) => {
            setDirectoryError(null);
            const cleanName = params.target_display_name.replace(/\s+/g, " ").trim();
            const roleLabels: Readonly<Record<string, string>> = {
              QUOTATION_ENGINEER: "Quotation Engineer",
              CATALOG_STEWARD: "Catalog Steward",
              SAFETY_APPROVER: "Safety Approver",
              FINOPS_ADMIN: "FinOps Admin",
            };
            const executeGrant = async (): Promise<void> => {
              const res = await postGrantTenantUserRole(personaLens, {
                ...params,
                target_display_name: cleanName,
              });
              setDirectoryBrowseCandidates([]);
              setDirectoryCandidates([]);
              setGrantSuccessSeq((v) => v + 1);
              setStatusMessage(
                res.proposal
                  ? `Submitted role proposal for ${cleanName} (${roleLabels[params.role_code] ?? params.role_code}).`
                  : `Granted ${cleanName} (${roleLabels[params.role_code] ?? params.role_code}) immediate access.`
              );
              await loadOperationsTeamAndPulse();
            };
            return runWithStepUpGuardAsync("Grant Team Member Access", executeGrant, {
              onStepUpNeeded: () => {
                pendingAfterStepUpRef.current = () => {
                  void runWithStepUpGuardAsync("Grant Team Member Access", executeGrant, {
                    onErrorMessage: setDirectoryError,
                  });
                };
              },
              onErrorMessage: setDirectoryError,
            });
          }}
          onCountersignAccessProposal={(proposalId) => {
            runWithStepUpGuard("Countersign Team Role Proposal", async () => {
              await postCountersignUserAccessProposal(personaLens, proposalId);
              setDirectoryBrowseCandidates([]);
              setDirectoryCandidates([]);
              setStatusMessage("Countersigned and activated team member role grant.");
              await loadOperationsTeamAndPulse();
            });
          }}
          onRevokeUserAccess={(params) => {
            runWithStepUpGuard("Revoke User Access", async () => {
              await postRevokeTenantUserAccess(personaLens, params.targetOid, {
                role_codes: params.roleCodes,
                suspend_all_access: params.suspendAllAccess,
                reason: params.reason,
                continuity_override_reason: params.continuityOverrideReason,
              });
              setDirectoryBrowseCandidates([]);
              setDirectoryCandidates([]);
              setStatusMessage("Revoked user access and activated sub-second session cutoff.");
              await loadOperationsTeamAndPulse();
            });
          }}
          onUpdateRoutingMember={(engineerOid, params) => {
            runWithStepUpGuard(
              "Update Engineer Routing Settings",
              async () => {
                await putEngineerRosterEntry(personaLens, engineerOid, params);
                setStatusMessage(`Updated routing settings for ${params.engineer_display_name}.`);
                await loadOperationsTeamAndPulse();
              },
              3600
            );
          }}
          onOpenQueueLimits={() => {
            if (!routingPolicy) {
              void fetchQueueRoutingPolicy(personaLens)
                .then((r) => setRoutingPolicy(r.policy))
                .catch((err: unknown) => captureQuietOrSurfaceError("ControlPlane.routingPolicy", err));
            }
          }}
          onSaveQueueLimits={(limits) => {
            runWithStepUpGuard(
              "Save Enquiry Queue Limits",
              async () => {
                const res = await putQueueRoutingPolicy(personaLens, {
                  routing_mode: routingPolicy?.routing_mode ?? "HYBRID_OPTION_C",
                  max_active_cases_per_engineer: limits.max_active_cases_per_engineer,
                  soft_wip_warn_threshold: limits.soft_wip_warn_threshold,
                  fast_lane_reserved_slots: limits.fast_lane_reserved_slots,
                  anti_shedding_floor_minutes: routingPolicy?.anti_shedding_floor_minutes ?? 360,
                  complexity_escalation_threshold: routingPolicy?.complexity_escalation_threshold ?? 50,
                });
                setRoutingPolicy(res.policy);
                setStatusMessage("Saved enquiry queue limits.");
              },
              3600
            );
          }}
          watchedFolders={daemons}
          selectedFolderRuns={selectedFolderRuns}
          deadLetters={deadLetters}
          onDownloadSyncKit={() => {
            setBusy(true);
            setErrorMessage(null);
            void downloadSyncDaemonCliKit(personaLens)
              .then(({ blob, filename }) => {
                const url = URL.createObjectURL(blob);
                try {
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = filename;
                  document.body.appendChild(a);
                  a.click();
                  a.remove();
                } finally {
                  // Revoking in the same tick can cancel the download before it starts.
                  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
                }
                setStatusMessage(`Started download of ${filename}.`);
              })
              .catch((err: unknown) =>
                setErrorMessage(reportUiDiagnosticError("ControlPlane.downloadSyncKit", err))
              )
              .finally(() => setBusy(false));
          }}
          onInspectFolderRuns={(daemonId, daemonName) => {
            void fetchSyncDaemonRuns(personaLens, daemonId)
              .then((res) => setSelectedFolderRuns({ daemonId, daemonName, runs: res.runs }))
              .catch((err: unknown) =>
                setErrorMessage(reportUiDiagnosticError("ControlPlane.folderRuns", err))
              );
          }}
          onToggleWatchedFolderPause={(daemonId, nextActive) => {
            runWithStepUpGuard(
              nextActive ? "Resume Watched Folder" : "Pause Watched Folder",
              async () => {
                const nextStatus = nextActive ? "ACTIVE" : "PAUSED";
                await postMutateSyncDaemonStatus(personaLens, daemonId, {
                  new_status: nextStatus,
                  reason: `Operator switched watched folder to ${nextStatus}`,
                });
                setStatusMessage(nextActive ? "Resumed watched folder sync." : "Paused watched folder sync.");
                await loadWatchedFoldersSection();
              },
              nextActive ? 3600 : null
            );
          }}
          onRevokeWatchedFolder={(daemonId) => {
            runWithStepUpGuard(
              "Revoke Watched Folder Connection",
              async () => {
                await postRevokeSyncDaemon(personaLens, daemonId, "Revoked watched folder connection from Control Plane");
                broadcastSafetyRevocationSeq(Date.now());
                setStatusMessage("Revoked watched folder connection.");
                await loadWatchedFoldersSection();
              },
              null
            );
          }}
          onDismissDeadLetter={(deadLetterId) => {
            runWithStepUpGuard(
              "Dismiss Failed Sync File",
              async () => {
                await postResolveSyncDaemonDeadLetter(personaLens, deadLetterId, {
                  resolution_action: "DISMISSED",
                  note: "Dismissed from Control Plane Watched Folders",
                });
                await loadWatchedFoldersSection();
              },
              3600
            );
          }}
          onConnectWatchedFolder={(params) => {
            runWithStepUpGuard(
              "Connect Watched Folder",
              async () => {
                const res = await postRegisterSyncDaemon(personaLens, params);
                setStatusMessage(`Connected watched folder ${res.daemon.daemon_name}.`);
                await loadWatchedFoldersSection();
              },
              3600
            );
          }}
          supplyBrakeEngaged={Boolean(
            closureOverview?.emergency_brake?.engaged ?? pulse?.supply_brake_engaged
          )}
          supplyBrakeReason={closureOverview?.emergency_brake?.reason ?? null}
          demandAutonomy={demandOverview?.autonomy_state ?? null}
          recallWindowDays={recallWindowDays}
          recallItems={recallItems}
          onToggleSupplyCompilationPause={(params) => {
            const maxAge = params.engaged ? null : 900;
            runWithStepUpGuard(
              params.engaged ? "Pause Catalog Compilation" : "Resume Catalog Compilation",
              async () => {
                await postMutateSupplyEmergencyBrake(personaLens, params);
                setStatusMessage(
                  params.engaged ? "Paused catalog compilation." : "Resumed catalog compilation."
                );
                await loadSafetyAutonomySection();
              },
              maxAge
            );
          }}
          onMutateDemandAutonomy={(params) => {
            const isEngagingHold =
              params.actionKind === "KILL_SWITCH_ENGAGED" && params.emergencyKillSwitchEngaged;
            runWithStepUpGuard(
              isEngagingHold ? "Hold Autonomous Quoting" : "Update Quoting Assistance Policy",
              async () => {
                await postMutateDemandKillSwitch(personaLens, {
                  action_kind: params.actionKind,
                  new_autonomy_tier: params.newAutonomyTier,
                  new_nursery_stage: params.newNurseryStage,
                  emergency_kill_switch_engaged: params.emergencyKillSwitchEngaged,
                  reason_text: params.reasonText,
                });
                setStatusMessage("Updated quoting autonomy controls.");
                await loadSafetyAutonomySection();
              },
              isEngagingHold ? null : 900
            );
          }}
          onOpenQuoteRevision={onOpenQuoteRevision}
          wormAudit={wormAudit ?? initialWormPinsData}
          wormEventFilter={wormEventFilter}
          wormSearchQuery={wormSearch}
          wormLoading={wormLoading}
          offlineVerifyResult={offlineVerify}
          breakGlassEvents={
            (diagAudit?.raw_prompt_exposure_events ?? []) as ReadonlyArray<{
              readonly event_id?: string;
              readonly recorded_at_utc?: string;
            }>
          }
          onChangeWormFilter={(nextFilter) => {
            setWormEventFilter(nextFilter);
            void loadActivityComplianceSection(nextFilter, wormSearch);
          }}
          onChangeWormSearch={(nextQuery) => {
            setWormSearch(nextQuery);
            if (wormSearchDebounceRef.current !== null) {
              window.clearTimeout(wormSearchDebounceRef.current);
            }
            wormSearchDebounceRef.current = window.setTimeout(() => {
              wormSearchDebounceRef.current = null;
              void loadActivityComplianceSection(wormEventFilter, nextQuery);
            }, 250);
          }}
          onVerifyAuditChain={() => {
            setBusy(true);
            setErrorMessage(null);
            void postLegalHoldOfflineVerify(personaLens, 100)
              .then((res) => {
                setOfflineVerify(res);
                setStatusMessage(`Verified ${res.checked_row_count} cryptographic audit seals.`);
              })
              .catch((err: unknown) =>
                setErrorMessage(reportUiDiagnosticError("ControlPlane.verifyChain", err))
              )
              .finally(() => setBusy(false));
          }}
          onOpenSigningKeys={() => {
            setSigningKeysOpen(true);
            if (!closureOverview) {
              void fetchSupplyClosureOverview(personaLens)
                .then(setClosureOverview)
                .catch((err: unknown) => captureQuietOrSurfaceError("ControlPlane.keyringLoad", err));
            }
          }}
        />
      ) : (
        <ControlPlaneSpendView
          canGovernSpend={canGovernControlPlane}
          busy={busy}
          finopsSummary={finopsData?.summary ?? null}
          partition={wall4Partition}
          workerBand={closureOverview?.finops_envelopes?.band ?? null}
          maxWorkerConcurrency={closureOverview?.finops_envelopes?.max_worker_concurrency ?? null}
          monthlyCeilingMicroInr={closureOverview?.finops_envelopes?.monthly_ceiling_micro_inr ?? null}
          pendingCaseRequests={caseRequests.filter((r) => r.status === "PENDING")}
          approvedCaseExtensions={caseExtensions}
          onSelectBudgetSplitPreset={(params) => {
            runWithStepUpGuard(
              "Update Monthly Budget Split",
              async () => {
                const res = await putWall4BudgetPartition(personaLens, {
                  preset_code: params.presetCode,
                  demand_monthly_cap_micro_inr: params.demandInr * 1_000_000,
                  supply_delta_monthly_cap_micro_inr: params.supplyInr * 1_000_000,
                  safety_reserve_monthly_cap_micro_inr: params.safetyInr * 1_000_000,
                  uat_shadow_monthly_cap_micro_inr: params.uatInr * 1_000_000,
                  per_build_fuse_micro_inr: 500_000_000,
                  reason: "Updated monthly budget allocation split via Control Plane",
                });
                setWall4Partition(res.partition);
                setStatusMessage("Updated monthly budget allocation split.");
              },
              3600
            );
          }}
          onAdjustMonthlyCeiling={(newCeilingMicroInr, reason) => {
            runWithStepUpGuard(
              "Adjust Monthly Budget Ceiling",
              async () => {
                await postFinOpsEnvelopeTopUp(personaLens, {
                  newMonthlyCeilingMicroInr: newCeilingMicroInr,
                  reason,
                });
                const refreshed = await fetchSupplyClosureOverview(personaLens);
                setClosureOverview(refreshed);
                setStatusMessage("Updated monthly cloud spend ceiling.");
              },
              3600
            );
          }}
          onReconcileAzureInvoice={(params) => {
            runWithStepUpGuard(
              "Reconcile Monthly Azure Statement",
              async () => {
                await postCalibrateSupplyFinops(personaLens, params);
                setStatusMessage(`Reconciled monthly statement for ${params.billingPeriodYyyymm}.`);
              },
              3600
            );
          }}
          onApproveCaseException={(params) => {
            runWithStepUpGuard(
              "Approve Case Budget Request",
              async () => {
                await postExtendCaseFinOpsCap(personaLens, params.quoteCaseUuid, {
                  approved_delta_micro_inr: params.approvedDeltaMicroInr,
                  reason: params.reason,
                });
                setStatusMessage("Approved case budget exception.");
                await loadSpendSegment();
              },
              3600
            );
          }}
        />
      )}

      <div
        style={{
          fontSize: "11.5px",
          color: "#86868B",
          textAlign: "center",
          paddingTop: "4px",
        }}
      >
        Data Residency: India · Zero Training Retention
      </div>

      <SigningKeysSheet
        open={signingKeysOpen}
        activeNotaryKeyId={
          (wormAudit ?? initialWormPinsData)?.active_notary_key_id ??
          closureOverview?.keyring?.find((k) => k.lifecycle_state === "ACTIVE")?.key_id ??
          null
        }
        keyring={closureOverview?.keyring ?? []}
        canGovernKeys={canGovernControlPlane}
        busy={busy}
        onRetireKey={(keyId) => {
          runWithStepUpGuard("Retire Signing Key", async () => {
            await postKeyringTransition(personaLens, {
              keyId,
              newState: "RETIRED_VERIFY_ONLY",
            });
            const refreshed = await fetchSupplyClosureOverview(personaLens);
            setClosureOverview(refreshed);
            setStatusMessage(`Retired signing key ${keyId} to verify-only status.`);
          });
        }}
        onClose={() => setSigningKeysOpen(false)}
      />

      <StepUpVerifySheet
        open={stepUpSheetOpen}
        authAgeSeconds={principal?.auth_age_seconds}
        pendingActionLabel={pendingStepUpActionLabel}
        busy={busy}
        onConfirmVerify={() => {
          stepUpAwaitingRef.current = true;
          setStepUpSheetOpen(false);
          onRequestStepUpReauth();
        }}
        onCancel={() => {
          stepUpAwaitingRef.current = false;
          pendingAfterStepUpRef.current = null;
          setStepUpSheetOpen(false);
          setPendingStepUpActionLabel(null);
        }}
      />
    </div>
  );
}

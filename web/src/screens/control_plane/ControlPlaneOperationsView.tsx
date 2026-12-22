/**
 * Props-Pure Apple HIG `Control Plane -> Operations` View
 * (`web/src/screens/control_plane/ControlPlaneOperationsView.tsx` — `FR-01`, `FR-02 § 2.2`, `FR-04`).
 *
 * Consolidates plant dispatch operations into:
 * - 3-Metric Apple Status Strip (`Enquiry Queue`, `Team & 2-Key Continuity`, `Safety Status`)
 * - Responsive macOS-style Left Navigation Rail (`< 900px` horizontal pill strip):
 *   1. `Team & Routing` (`data-testid="screen4-backup-roster-card"`)
 *   2. `Watched Folders` (with conditional Dead-Letter card only when failures exist)
 *   3. `Safety & Autonomy` (consolidating Quoting Hold, Catalog Pause & `recall-radar-120d-banner`)
 *   4. `Activity & Compliance` (unified cryptographic audit timeline + `Signing Keys ›`)
 *
 * Strictly props-pure (zero network client imports, zero direct HTTP calls, zero Web Storage, zero raw HTML).
 */

import { useEffect, useState } from "preact/hooks";
import { ChevronRightIcon, CloseIcon, LockIcon, SearchIcon } from "../../components/AppleIcons";
import type {
  DirectoryUserCandidateDto,
  GovernanceWormPinsPayload,
  SystemRoleCode,
  TenantAccessRosterOverviewDto,
  TwoKeyPeerSignerIdentityDto,
  WormGovernancePinDto,
} from "../../types/api";
import type {
  DemandAutonomyKillSwitchStateDto,
  DemandKillSwitchActionKind,
  NurseryRolloutStage,
  QuoteAutonomyTier,
  RecallRadarItemDto,
} from "../../types/demandGlassbox";
import { findSupplyWall1CurrencyViolation } from "../../types/supplyPureGuards";

export type OperationsSectionId =
  | "TEAM_ROUTING"
  | "WATCHED_FOLDERS"
  | "SAFETY_AUTONOMY"
  | "ACTIVITY_COMPLIANCE";

export interface OpsPulseViewDto {
  readonly active_demand_cases_count: number;
  readonly queued_demand_jobs_count: number;
  readonly oldest_queued_job_age_seconds: number;
  readonly pending_safety_proposals_count: number;
  readonly active_daemons_count: number;
  readonly dead_letter_count_24h: number;
  readonly supply_brake_engaged: boolean;
}

export interface EngineerRoutingMemberViewDto {
  readonly engineer_entra_oid: string;
  readonly engineer_display_name: string;
  readonly is_senior_reviewer: boolean;
  readonly is_available: boolean;
  readonly max_wip_cap: number;
  readonly specialties?: readonly string[];
}

export interface QueueLimitsViewDto {
  readonly max_active_cases_per_engineer: number;
  readonly soft_wip_warn_threshold: number;
  readonly fast_lane_reserved_slots: number;
}

export interface WatchedFolderConnectionViewDto {
  readonly daemon_id: string;
  readonly daemon_name: string;
  readonly daemon_mode: string;
  readonly status: string;
  readonly allowed_watch_root_hint: string;
  readonly max_files_per_hour: number;
}

export interface WatchedFolderRunViewDto {
  readonly run_id: string;
  readonly run_status: string;
  readonly files_scanned: number;
  readonly files_uploaded: number;
  readonly files_quarantined: number;
  readonly error_count: number;
}

export interface WatchedFolderDeadLetterViewDto {
  readonly dead_letter_id: string;
  readonly relative_path: string;
  readonly error_code: string;
  readonly error_detail: string;
  readonly resolved_status: string;
}

export interface OfflineChainVerifyResultViewDto {
  readonly chain_valid: boolean;
  readonly checked_row_count: number;
  readonly active_notary_key_id?: string | null;
}

export interface BreakGlassExposureNoticeViewDto {
  readonly event_id?: string;
  readonly recorded_at_utc?: string;
  readonly actor_display?: string;
  readonly summary?: string;
}

export interface ControlPlaneOperationsViewProps {
  readonly activeSection: OperationsSectionId;
  readonly onSelectSection: (section: OperationsSectionId) => void;
  readonly canGovernOps: boolean;
  readonly canPauseCatalogCompilation?: boolean;
  readonly currentPrincipalOid: string;
  readonly busy: boolean;

  // Status strip & Team/Routing props
  readonly pulse: OpsPulseViewDto | null;
  readonly accessRoster: TenantAccessRosterOverviewDto | null;
  readonly fallbackPeerSigners: readonly TwoKeyPeerSignerIdentityDto[];
  readonly fallbackStewardCount: number;
  readonly fallbackSafetyCount: number;
  readonly fallbackTwoKeyHealthy: boolean;
  readonly routingRoster: readonly EngineerRoutingMemberViewDto[];
  readonly queueLimits: QueueLimitsViewDto | null;
  readonly directoryCandidates: readonly DirectoryUserCandidateDto[];
  readonly directorySearching: boolean;
  readonly directoryError?: string | null;
  readonly grantSuccessSeq?: number;
  readonly onSearchDirectory: (query: string) => void;
  readonly onGrantUserRole: (params: {
    readonly target_entra_oid: string;
    readonly target_entra_tid?: string | null;
    readonly target_display_name: string;
    readonly target_upn: string;
    readonly role_code: SystemRoleCode;
    readonly confirm_external_guest: boolean;
    readonly justification: string;
    readonly enroll_in_routing_roster: boolean;
    readonly is_senior_reviewer: boolean;
    readonly max_wip_cap: number;
    readonly specialty_families: readonly string[];
  }) => Promise<boolean>;
  readonly onCountersignAccessProposal: (proposalId: string) => void;
  readonly onRevokeUserAccess: (params: {
    readonly targetOid: string;
    readonly roleCodes: readonly SystemRoleCode[];
    readonly suspendAllAccess: boolean;
    readonly reason: string;
    readonly continuityOverrideReason: string | null;
  }) => void;
  readonly onUpdateRoutingMember: (
    engineerOid: string,
    params: {
      readonly engineer_display_name: string;
      readonly is_senior_reviewer: boolean;
      readonly is_available: boolean;
      readonly max_wip_cap: number;
      readonly specialties: readonly string[];
    }
  ) => void;
  readonly onOpenQueueLimits: () => void;
  readonly onSaveQueueLimits: (limits: QueueLimitsViewDto) => void;

  // Watched Folders props
  readonly watchedFolders: readonly WatchedFolderConnectionViewDto[];
  readonly selectedFolderRuns: {
    readonly daemonId: string;
    readonly daemonName: string;
    readonly runs: readonly WatchedFolderRunViewDto[];
  } | null;
  readonly deadLetters: readonly WatchedFolderDeadLetterViewDto[];
  readonly onDownloadSyncKit: () => void;
  readonly onInspectFolderRuns: (daemonId: string, daemonName: string) => void;
  readonly onToggleWatchedFolderPause: (daemonId: string, nextActive: boolean) => void;
  readonly onRevokeWatchedFolder: (daemonId: string) => void;
  readonly onDismissDeadLetter: (deadLetterId: string) => void;
  readonly onConnectWatchedFolder: (params: {
    readonly daemon_name: string;
    readonly sync_mode: "DEMAND_INTAKE" | "SUPPLY_SYNC";
    readonly entra_app_client_id: string;
    readonly entra_service_principal_oid: string;
    readonly cert_thumbprint_sha256: string;
    readonly watched_root_label: string;
    readonly max_files_per_hour: number;
  }) => void;

  // Safety & Autonomy props
  readonly supplyBrakeEngaged: boolean;
  readonly supplyBrakeReason: string | null;
  readonly demandAutonomy: DemandAutonomyKillSwitchStateDto | null;
  readonly recallWindowDays: number;
  readonly recallItems: readonly RecallRadarItemDto[];
  readonly onToggleSupplyCompilationPause: (params: {
    readonly engaged: boolean;
    readonly reasonCode: string;
    readonly rationale: string;
  }) => void;
  readonly onMutateDemandAutonomy: (params: {
    readonly actionKind: DemandKillSwitchActionKind;
    readonly newAutonomyTier: QuoteAutonomyTier;
    readonly newNurseryStage: NurseryRolloutStage;
    readonly emergencyKillSwitchEngaged: boolean;
    readonly reasonText: string;
  }) => void;
  readonly onOpenQuoteRevision: (quoteCaseUuid: string, revisionLabel: string) => void;

  // Activity & Compliance props
  readonly wormAudit: GovernanceWormPinsPayload | null;
  readonly wormEventFilter: string;
  readonly wormSearchQuery: string;
  readonly wormLoading: boolean;
  readonly offlineVerifyResult: OfflineChainVerifyResultViewDto | null;
  readonly breakGlassEvents: readonly BreakGlassExposureNoticeViewDto[];
  readonly onChangeWormFilter: (eventType: string) => void;
  readonly onChangeWormSearch: (query: string) => void;
  readonly onVerifyAuditChain: () => void;
  readonly onOpenSigningKeys: () => void;
}

const ROLE_DISPLAY_LABELS: Readonly<Record<string, string>> = {
  QUOTATION_ENGINEER: "Quotation Engineer",
  CATALOG_STEWARD: "Catalog Steward",
  SAFETY_APPROVER: "Safety Approver",
  FINOPS_ADMIN: "FinOps Admin",
  PLATFORM_DIAGNOSTICS_DEV: "Diagnostics Developer",
};

const GOVERNABLE_ROLES: readonly SystemRoleCode[] = [
  "QUOTATION_ENGINEER",
  "CATALOG_STEWARD",
  "SAFETY_APPROVER",
  "FINOPS_ADMIN",
];

function cleanDisplayName(raw: string): string {
  return raw.replace(/\s+/g, " ").trim();
}

function pickFirstUnassignedRole(activeRoles: readonly string[]): SystemRoleCode {
  const activeSet = new Set(activeRoles);
  return GOVERNABLE_ROLES.find((r) => !activeSet.has(r)) ?? "QUOTATION_ENGINEER";
}

const COMPILATION_PAUSE_REASONS: ReadonlyArray<{
  readonly code: string;
  readonly label: string;
}> = [
  { code: "SAFETY_AUDIT_HOLD", label: "Safety Audit Review" },
  { code: "AZURE_OCR_BUDGET_CAP", label: "Monthly OCR Spend Guard" },
  { code: "DUAL_KEY_ROTATION_MAINTENANCE", label: "Signing Key Maintenance" },
];

function humanizeRole(role: string): string {
  return ROLE_DISPLAY_LABELS[role] ?? role.replace(/_/g, " ").toLowerCase();
}

function humanizeAuditEvent(evType: string): string {
  const labels: Readonly<Record<string, string>> = {
    GOVERNANCE_PIN_VERIFIED: "Governance Verification Pin",
    STEWARD_CORRUPT_JOB_EXCLUDED: "Corrupt File Excluded",
    COHORT_MANIFEST_RATIFIED: "Catalog Cohort Published",
    STEWARD_TRIAGE_PINNED: "Brochure Slices Approved",
    SAFETY_CERT_RATIFIED: "Safety Certificate Ratified",
    STATUTORY_CERT_RATIFIED: "Statutory Certificate Ratified",
    STATUTORY_CERT_REVOKED: "Statutory Certificate Revoked",
    FINOPS_BUDGET_UPDATED: "Monthly Spend Ceiling Updated",
    FINOPS_ENVELOPE_TOPUP: "Monthly Spend Ceiling Adjusted",
    FINOPS_CASE_CAP_EXTENDED: "Case Budget Exception Approved",
    EPOCH_WORM_SEALED: "Catalog Epoch Sealed",
    USER_ACCESS_ROLE_PROPOSED: "Team Role Proposal Submitted",
    USER_ACCESS_ROLE_GRANTED: "Team Role Access Granted",
    USER_ACCESS_REVOKED: "Team Access Revoked",
    NORMATIVE_PACK_RELEASE_SEALED: "Industry Standards Pack Sealed",
    SUPPLY_COMPILATION_BRAKE_MUTATED: "Catalog Compilation Pause Updated",
    MUTATE_SUPPLY_COMPILATION_BRAKE: "Catalog Compilation Pause Updated",
    SYNC_DAEMON_GOVERNANCE_CHANGE: "Watched Folder Connection Updated",
    REGISTER_SYNC_DAEMON: "Watched Folder Registered",
    MUTATE_SYNC_DAEMON_STATUS: "Watched Folder Status Changed",
    REVOKE_SYNC_DAEMON: "Watched Folder Revoked",
    ROUTING_ROSTER_POLICY_CHANGED: "Enquiry Queue Limits Updated",
    DEV_RAW_PROMPT_EXPOSURE_AUDIT: "Support Break-Glass Diagnostic Inspection",
    PROPOSE_VERTICAL_PACK_BINDING: "Vertical Standards Pack Binding Proposed",
    BIND_VERTICAL_PACK: "Vertical Standards Pack Bound",
    VERTICAL_PACK_BINDING_RATIFIED: "Vertical Standards Pack Activated",
    SUPPLY_2TOUCH_PROPOSAL_RATIFIED: "2-Touch Governance Proposal Ratified",
  };
  return (
    labels[evType] ??
    evType
      .replace(/_/g, " ")
      .toLowerCase()
      .replace(/\b\w/g, (ch) => ch.toUpperCase())
  );
}

function summarizeWormPinActionAndTarget(pin: WormGovernancePinDto): {
  readonly title: string;
  readonly targetSummary: string | null;
} {
  const payload =
    pin.decision_payload && typeof pin.decision_payload === "object" ? pin.decision_payload : null;
  const rawAction =
    (payload && typeof payload.action === "string" && payload.action.trim()) ||
    (pin.reason_code && pin.reason_code.trim()) ||
    pin.event_type;
  const title = humanizeAuditEvent(rawAction);

  const parts: string[] = [];
  if (payload) {
    if (typeof payload.pack_code === "string" && payload.pack_code) {
      const ver = typeof payload.pack_version === "string" && payload.pack_version ? `@${payload.pack_version}` : "";
      parts.push(`${payload.pack_code}${ver}`);
    }
    if (typeof payload.proposal_kind === "string" && payload.proposal_kind) {
      parts.push(payload.proposal_kind);
    }
    if (typeof payload.target_ref === "string" && payload.target_ref) {
      parts.push(payload.target_ref);
    }
    if (typeof payload.family_code === "string" && payload.family_code) {
      parts.push(`family:${payload.family_code}`);
    }
    if (typeof payload.daemon_name === "string" && payload.daemon_name) {
      parts.push(payload.daemon_name);
    } else if (typeof payload.daemon_id === "string" && payload.daemon_id) {
      parts.push(`daemon:${payload.daemon_id.slice(0, 8)}`);
    }
    if (typeof payload.quote_case_uuid === "string" && payload.quote_case_uuid) {
      parts.push(`case:${payload.quote_case_uuid.slice(0, 8)}`);
    }
  }
  if (parts.length === 0 && pin.reason_code && pin.reason_code !== rawAction) {
    parts.push(pin.reason_code);
  }
  return {
    title,
    targetSummary: parts.length > 0 ? parts.join(" · ") : null,
  };
}

function formatShortTimestamp(iso: string | undefined): string {
  if (!iso) {
    return "Just now";
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return iso.slice(0, 16).replace("T", " ");
  }
  return d.toLocaleString("en-IN", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function isExternalGuestAccount(candidate: {
  readonly upn: string;
  readonly account_kind?: string;
}): boolean {
  return (
    candidate.account_kind === "EXTERNAL_GUEST" ||
    candidate.upn.toUpperCase().includes("#EXT#")
  );
}

export function ControlPlaneOperationsView(props: ControlPlaneOperationsViewProps) {
  const {
    activeSection,
    onSelectSection,
    canGovernOps,
    canPauseCatalogCompilation = false,
    currentPrincipalOid,
    busy,
    pulse,
    accessRoster,
    fallbackPeerSigners,
    fallbackStewardCount,
    fallbackSafetyCount,
    fallbackTwoKeyHealthy,
    routingRoster,
    queueLimits,
    directoryCandidates,
    directorySearching,
    directoryError = null,
    grantSuccessSeq = 0,
    onSearchDirectory,
    onGrantUserRole,
    onCountersignAccessProposal,
    onRevokeUserAccess,
    onUpdateRoutingMember,
    onOpenQueueLimits,
    onSaveQueueLimits,
    watchedFolders,
    selectedFolderRuns,
    deadLetters,
    onDownloadSyncKit,
    onInspectFolderRuns,
    onToggleWatchedFolderPause,
    onRevokeWatchedFolder,
    onDismissDeadLetter,
    onConnectWatchedFolder,
    supplyBrakeEngaged,
    supplyBrakeReason,
    demandAutonomy,
    recallWindowDays,
    recallItems,
    onToggleSupplyCompilationPause,
    onMutateDemandAutonomy,
    onOpenQuoteRevision,
    wormAudit,
    wormEventFilter,
    wormSearchQuery,
    wormLoading,
    offlineVerifyResult,
    breakGlassEvents,
    onChangeWormFilter,
    onChangeWormSearch,
    onVerifyAuditChain,
    onOpenSigningKeys,
  } = props;

  const [compactViewport, setCompactViewport] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth <= 900 : false
  );

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mq = window.matchMedia("(max-width: 900px)");
    const sync = (): void => setCompactViewport(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  // Add Team Member Sheet state (`Search + Dropdown` combobox)
  const [addMemberOpen, setAddMemberOpen] = useState(false);
  const [dirQuery, setDirQuery] = useState("");
  const [dirDropdownOpen, setDirDropdownOpen] = useState(false);
  const [highlightedIdx, setHighlightedIdx] = useState(0);
  const [selectedCandidate, setSelectedCandidate] = useState<DirectoryUserCandidateDto | null>(null);
  const [selectedRole, setSelectedRole] = useState<SystemRoleCode>("QUOTATION_ENGINEER");
  const [guestConfirmed, setGuestConfirmed] = useState(false);
  const [enrollInRouting, setEnrollInRouting] = useState(true);
  const [grantSeniorReviewer, setGrantSeniorReviewer] = useState(false);
  const [grantMaxWip, setGrantMaxWip] = useState("8");
  const [grantSpecialtiesCsv, setGrantSpecialtiesCsv] = useState("");
  const [grantJustification, setGrantJustification] = useState("");

  // Queue Limits Sheet state
  const [queueLimitsOpen, setQueueLimitsOpen] = useState(false);
  const [limitMaxActive, setLimitMaxActive] = useState("8");
  const [limitSoftWarn, setLimitSoftWarn] = useState("6");
  const [limitFastSlots, setLimitFastSlots] = useState("1");

  useEffect(() => {
    if (queueLimits) {
      setLimitMaxActive(String(queueLimits.max_active_cases_per_engineer));
      setLimitSoftWarn(String(queueLimits.soft_wip_warn_threshold));
      setLimitFastSlots(String(queueLimits.fast_lane_reserved_slots));
    }
  }, [queueLimits]);

  // Edit Engineer Routing Modal state
  const [editingEngineer, setEditingEngineer] = useState<EngineerRoutingMemberViewDto | null>(null);
  const [editWipCap, setEditWipCap] = useState("8");
  const [editSpecialties, setEditSpecialties] = useState("");
  const [editSenior, setEditSenior] = useState(false);

  // Revoke Access Modal state
  const [revokeTarget, setRevokeTarget] = useState<{
    readonly oid: string;
    readonly displayName: string;
    readonly roles: readonly SystemRoleCode[];
  } | null>(null);
  const [selectedRevokeRoles, setSelectedRevokeRoles] = useState<readonly SystemRoleCode[]>([]);
  const [suspendAllRevoke, setSuspendAllRevoke] = useState(true);
  const [revokeReason, setRevokeReason] = useState("");
  const [continuityOverride, setContinuityOverride] = useState("");

  useEffect(() => {
    if (grantSuccessSeq > 0) {
      setAddMemberOpen(false);
    }
  }, [grantSuccessSeq]);

  // Connect Watched Folder Sheet state
  const [connectFolderOpen, setConnectFolderOpen] = useState(false);
  const [folderName, setFolderName] = useState("");
  const [folderMode, setFolderMode] = useState<"DEMAND_INTAKE" | "SUPPLY_SYNC">("DEMAND_INTAKE");
  const [folderPathLabel, setFolderPathLabel] = useState("");
  const [folderRateLimit, setFolderRateLimit] = useState("500");
  const [folderClientId, setFolderClientId] = useState("");
  const [folderSpOid, setFolderSpOid] = useState("");
  const [folderCertSha, setFolderCertSha] = useState("");

  // Safety & Autonomy controls state
  const [pauseReasonCode, setPauseReasonCode] = useState<string>(COMPILATION_PAUSE_REASONS[0]!.code);
  const [pauseNote, setPauseNote] = useState("");
  const [autonomyTierDraft, setAutonomyTierDraft] = useState<QuoteAutonomyTier>(
    demandAutonomy?.configured_autonomy_tier ?? "ASSISTED_DRAFT_T1"
  );
  const [nurseryDraft, setNurseryDraft] = useState<NurseryRolloutStage>(
    demandAutonomy?.nursery_rollout_stage ?? "GRADUATED_CO_PILOT"
  );
  const [autonomyNote, setAutonomyNote] = useState("");

  useEffect(() => {
    if (demandAutonomy) {
      setAutonomyTierDraft(demandAutonomy.configured_autonomy_tier);
      setNurseryDraft(demandAutonomy.nursery_rollout_stage);
    }
  }, [demandAutonomy]);

  // Expandable forensic drawer per WORM event
  const [expandedEventId, setExpandedEventId] = useState<string | null>(null);

  const stewardCount = accessRoster?.active_steward_count ?? fallbackStewardCount;
  const safetyCount = accessRoster?.active_safety_approver_count ?? fallbackSafetyCount;
  const twoKeyHealthy =
    accessRoster?.healthy_two_key_continuity ??
    (stewardCount >= 2 && safetyCount >= 2 ? true : fallbackTwoKeyHealthy);
  const peerSigners =
    accessRoster && accessRoster.peer_signers.length > 0
      ? accessRoster.peer_signers
      : fallbackPeerSigners;

  const demandHoldEngaged = Boolean(demandAutonomy?.emergency_kill_switch_engaged);
  const anyHoldActive = supplyBrakeEngaged || demandHoldEngaged || recallItems.length > 0;
  const pendingAccessProposals = (accessRoster?.proposals ?? []).filter(
    (p) => p.proposal_status === "PENDING_COUNTERSIGN"
  );
  const totalPendingApprovals =
    (pulse?.pending_safety_proposals_count ?? 0) + pendingAccessProposals.length;

  // Merge active role bindings and routing roster into one unified team list,
  // excluding revoked users so revoked routing rows never appear as active engineers.
  const teamMap = new Map<
    string,
    {
      oid: string;
      displayName: string;
      upn: string;
      isExternalGuest: boolean;
      roles: SystemRoleCode[];
      routing: EngineerRoutingMemberViewDto | null;
    }
  >();
  const revokedBindingsByOid = new Map<
    string,
    {
      oid: string;
      displayName: string;
      upn: string;
      isExternalGuest: boolean;
      revokedRoles: SystemRoleCode[];
    }
  >();
  const revokedQeOids = new Set<string>();

  for (const b of accessRoster?.bindings ?? []) {
    if (b.binding_status !== "ACTIVE") {
      if (b.role_code === "QUOTATION_ENGINEER") {
        revokedQeOids.add(b.entra_oid);
      }
      const prevRev = revokedBindingsByOid.get(b.entra_oid);
      if (prevRev) {
        if (!prevRev.revokedRoles.includes(b.role_code)) {
          prevRev.revokedRoles.push(b.role_code);
        }
      } else {
        revokedBindingsByOid.set(b.entra_oid, {
          oid: b.entra_oid,
          displayName: b.display_name,
          upn: b.upn,
          isExternalGuest: b.is_external_guest,
          revokedRoles: [b.role_code],
        });
      }
      continue;
    }
    const existing = teamMap.get(b.entra_oid);
    if (existing) {
      if (!existing.roles.includes(b.role_code)) {
        existing.roles.push(b.role_code);
      }
    } else {
      teamMap.set(b.entra_oid, {
        oid: b.entra_oid,
        displayName: b.display_name,
        upn: b.upn,
        isExternalGuest: b.is_external_guest,
        roles: [b.role_code],
        routing: null,
      });
    }
  }

  for (const ps of peerSigners) {
    if (!teamMap.has(ps.entra_oid) && !revokedBindingsByOid.has(ps.entra_oid)) {
      teamMap.set(ps.entra_oid, {
        oid: ps.entra_oid,
        displayName: ps.display_name,
        upn: ps.upn_snapshot,
        isExternalGuest: ps.upn_snapshot.toUpperCase().includes("#EXT#"),
        roles: ps.roles.filter((r): r is SystemRoleCode => r in ROLE_DISPLAY_LABELS),
        routing: null,
      });
    }
  }

  for (const r of routingRoster) {
    const existing = teamMap.get(r.engineer_entra_oid);
    if (existing) {
      const hasActiveQe = existing.roles.includes("QUOTATION_ENGINEER");
      if (hasActiveQe || !revokedQeOids.has(r.engineer_entra_oid)) {
        existing.routing = r;
        if (!hasActiveQe) {
          existing.roles.push("QUOTATION_ENGINEER");
        }
      }
    } else if (!revokedBindingsByOid.has(r.engineer_entra_oid)) {
      teamMap.set(r.engineer_entra_oid, {
        oid: r.engineer_entra_oid,
        displayName: r.engineer_display_name,
        upn: "",
        isExternalGuest: false,
        roles: ["QUOTATION_ENGINEER"],
        routing: r,
      });
    }
  }

  const unifiedTeamMembers = Array.from(teamMap.values());
  const revokedOnlyMembers = Array.from(revokedBindingsByOid.values()).filter(
    (rev) => !teamMap.has(rev.oid)
  );
  const activeRoutingCount = unifiedTeamMembers.filter((m) => m.routing !== null).length;
  const pauseWall1Violation = findSupplyWall1CurrencyViolation(pauseNote);
  const selectedIsGuest = selectedCandidate ? isExternalGuestAccount(selectedCandidate) : false;
  const selectedActiveRoles: readonly SystemRoleCode[] = selectedCandidate
    ? Array.from(
        new Set<SystemRoleCode>([
          ...((selectedCandidate.active_roles ?? []).filter(
            (r): r is SystemRoleCode => r in ROLE_DISPLAY_LABELS
          )),
          ...(teamMap.get(selectedCandidate.entra_oid)?.roles ?? []),
        ])
      )
    : [];
  const selectedPendingRoles: readonly string[] = selectedCandidate
    ? pendingAccessProposals
        .filter((p) => p.target_entra_oid === selectedCandidate.entra_oid)
        .map((p) => p.requested_role_code)
    : [];
  const selectedRoleAlreadyActive = Boolean(
    selectedCandidate && selectedActiveRoles.includes(selectedRole)
  );
  // Exactly what is ticked. Suspending revokes every role; otherwise an empty selection means
  // nothing to revoke (the confirm button is disabled), never "all roles".
  const effectiveRevokeRoles: readonly SystemRoleCode[] = !revokeTarget
    ? []
    : suspendAllRevoke
      ? revokeTarget.roles
      : selectedRevokeRoles;
  const requiresContinuityOverride = Boolean(
    revokeTarget &&
      ((effectiveRevokeRoles.includes("CATALOG_STEWARD") && stewardCount <= 2) ||
        (effectiveRevokeRoles.includes("SAFETY_APPROVER") && safetyCount <= 2))
  );

  const navItems: ReadonlyArray<{ readonly id: OperationsSectionId; readonly label: string; readonly badge?: string }> = [
    {
      id: "TEAM_ROUTING",
      label: "Team & Routing",
      badge: pendingAccessProposals.length > 0 ? String(pendingAccessProposals.length) : undefined,
    },
    {
      id: "WATCHED_FOLDERS",
      label: "Watched Folders",
      badge: deadLetters.length > 0 ? String(deadLetters.length) : undefined,
    },
    {
      id: "SAFETY_AUTONOMY",
      label: "Safety & Autonomy",
      badge: recallItems.length > 0 ? String(recallItems.length) : undefined,
    },
    {
      id: "ACTIVITY_COMPLIANCE",
      label: "Activity & Compliance",
    },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px" }} data-testid="control-plane-operations-view">
      {/* 3-Metric Apple Status Strip */}
      <div
        class="ap-tabular"
        data-testid="control-plane-ops-status-strip"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: "12px",
        }}
      >
        <div
          class="ap-card"
          style={{ padding: "14px 18px", background: "#F5F5F7", borderColor: "rgba(0,0,0,0.06)" }}
        >
          <div style={{ fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>Enquiry Queue</div>
          <div style={{ fontSize: "18px", fontWeight: 600, color: "#1D1D1F", marginTop: "4px" }}>
            {pulse?.active_demand_cases_count ?? 0} Active · {pulse?.queued_demand_jobs_count ?? 0} Queued
          </div>
          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "3px" }}>
            {(pulse?.oldest_queued_job_age_seconds ?? 0) > 0
              ? `Oldest queued enquiry: ${Math.ceil((pulse?.oldest_queued_job_age_seconds ?? 0) / 60)}m`
              : "Balanced workload dispatch active"}
          </div>
        </div>

        <div
          class="ap-card"
          style={{ padding: "14px 18px", background: "#F5F5F7", borderColor: "rgba(0,0,0,0.06)" }}
        >
          <div style={{ fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>Team &amp; 2-Key Continuity</div>
          <div
            style={{
              fontSize: "18px",
              fontWeight: 600,
              color: twoKeyHealthy ? "#15803D" : "#B45309",
              marginTop: "4px",
            }}
          >
            {twoKeyHealthy ? "2-Key Ready" : "Peer Signer Needed"}
          </div>
          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "3px" }}>
            Stewards: {stewardCount} · Safety: {safetyCount} · Routing Engineers: {activeRoutingCount}
          </div>
        </div>

        <div
          class="ap-card"
          style={{
            padding: "14px 18px",
            background: anyHoldActive ? "#FFFDF5" : "#F5F5F7",
            borderColor: anyHoldActive ? "#FDE68A" : "rgba(0,0,0,0.06)",
          }}
        >
          <div style={{ fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>Safety Status</div>
          <div
            style={{
              fontSize: "18px",
              fontWeight: 600,
              color: anyHoldActive ? "#B45309" : "#15803D",
              marginTop: "4px",
            }}
          >
            {anyHoldActive ? "Operational Hold Active" : "All Systems Clear"}
          </div>
          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "3px" }}>
            {totalPendingApprovals > 0
              ? `${totalPendingApprovals} peer approval(s) awaiting review`
              : "0 open recalls or pending approvals"}
          </div>
        </div>
      </div>

      {/* macOS-Style Left Navigation Rail + Focused Section Canvas */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: compactViewport ? "1fr" : "216px minmax(0, 1fr)",
          gap: "20px",
          alignItems: "start",
        }}
      >
        <nav
          aria-label="Operations Categories"
          data-testid="control-plane-ops-rail"
          class="ap-card"
          style={{
            padding: "8px",
            display: "flex",
            flexDirection: compactViewport ? "row" : "column",
            gap: "4px",
            overflowX: compactViewport ? "auto" : "visible",
          }}
        >
          {navItems.map((item) => {
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                data-testid={`ops-rail-${item.id.toLowerCase()}`}
                onClick={() => onSelectSection(item.id)}
                style={{
                  border: "none",
                  borderRadius: "10px",
                  padding: "9px 12px",
                  background: active ? "rgba(0, 113, 227, 0.10)" : "transparent",
                  color: active ? "#0071E3" : "#1D1D1F",
                  fontFamily: "var(--ap-font)",
                  fontSize: "13px",
                  fontWeight: active ? 600 : 500,
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "8px",
                  textAlign: "left",
                  whiteSpace: "nowrap",
                  flexShrink: 0,
                }}
              >
                <span>{item.label}</span>
                {item.badge && (
                  <span
                    class="ap-tabular"
                    style={{
                      padding: "1px 7px",
                      borderRadius: "999px",
                      fontSize: "11px",
                      fontWeight: 600,
                      background: active ? "#0071E3" : "#FEF3C7",
                      color: active ? "#FFFFFF" : "#92400E",
                    }}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div style={{ display: "flex", flexDirection: "column", gap: "18px", minWidth: 0 }}>
          {activeSection === "TEAM_ROUTING" && (
            <section
              class="ap-card"
              data-testid="screen4-backup-roster-card"
              style={{ padding: "22px", display: "flex", flexDirection: "column", gap: "18px" }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  flexWrap: "wrap",
                  gap: "12px",
                }}
              >
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
                      Team &amp; Enquiry Routing
                    </h2>
                    <span
                      style={{
                        padding: "3px 10px",
                        borderRadius: "999px",
                        fontSize: "11.5px",
                        fontWeight: 600,
                        background: twoKeyHealthy ? "#E8F8EE" : "#FEF3C7",
                        color: twoKeyHealthy ? "#15803D" : "#92400E",
                      }}
                    >
                      {twoKeyHealthy
                        ? `2-Key Continuity Healthy (Stewards ${stewardCount} · Safety ${safetyCount})`
                        : `2-Key Warning (Stewards ${stewardCount} · Safety ${safetyCount} — target ≥ 2 each)`}
                    </span>
                  </div>
                  <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                    Manage corporate directory access, 2-key peer signers, and engineer enquiry routing limits.
                  </p>
                </div>

                {canGovernOps && (
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      data-testid="open-queue-limits-btn"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      onClick={() => {
                        onOpenQueueLimits();
                        setQueueLimitsOpen(true);
                      }}
                    >
                      Queue Limits
                    </button>
                    <button
                      type="button"
                      data-testid="open-add-team-member-btn"
                      class="ap-btn ap-btn-primary ap-btn-sm"
                      onClick={() => {
                        setSelectedCandidate(null);
                        setDirQuery("");
                        setGuestConfirmed(false);
                        setGrantJustification("");
                        setDirDropdownOpen(true);
                        setHighlightedIdx(0);
                        setAddMemberOpen(true);
                        onSearchDirectory("");
                      }}
                    >
                      + Add Team Member
                    </button>
                  </div>
                )}
              </div>

              {/* Named 2-Key Peer Signers Readiness Strip (`CLAIM-FR04-06`) */}
              {peerSigners.length > 0 && (
                <div
                  data-testid="named-two-key-peer-signers"
                  style={{
                    padding: "12px 14px",
                    borderRadius: "12px",
                    background: "#F5F5F7",
                    display: "flex",
                    flexDirection: "column",
                    gap: "8px",
                  }}
                >
                  <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#424245" }}>
                    Named 2-Key Governance Signers ({peerSigners.length})
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {peerSigners.map((ps) => (
                      <div
                        key={ps.entra_oid}
                        style={{
                          padding: "7px 11px",
                          borderRadius: "10px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.07)",
                          fontSize: "12px",
                          display: "flex",
                          flexDirection: "column",
                          gap: "2px",
                        }}
                      >
                        <strong style={{ color: "#1D1D1F" }}>
                          {ps.display_name}
                          {ps.entra_oid === currentPrincipalOid ? " (You)" : ""}
                        </strong>
                        {ps.upn_snapshot && (
                          <span style={{ fontSize: "11px", color: "#6E6E73" }}>{ps.upn_snapshot}</span>
                        )}
                        <span style={{ fontSize: "11px", color: "#0071E3", fontWeight: 500 }}>
                          {ps.roles.map(humanizeRole).join(" · ")}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {activeRoutingCount === 0 && (
                <div
                  data-testid="routing-readiness-callout"
                  style={{
                    padding: "11px 14px",
                    borderRadius: "10px",
                    background: "#FFFBEB",
                    border: "1px solid #FDE68A",
                    color: "#92400E",
                    fontSize: "12.5px",
                  }}
                >
                  <strong>Pre-Handover Routing Check:</strong> No Quotation Engineers are enrolled in the live
                  enquiry routing roster yet. Add a Quotation Engineer before enabling customer RFQ dispatch.
                </div>
              )}

              {/* Pending Role Approvals Strip (legacy proposals can be activated directly in 1-Touch) */}
              {pendingAccessProposals.length > 0 && (
                <div
                  data-testid="pending-two-touch-access-proposals"
                  style={{
                    padding: "14px",
                    borderRadius: "12px",
                    background: "#FFFBEB",
                    border: "1px solid #FCD34D",
                    display: "flex",
                    flexDirection: "column",
                    gap: "10px",
                  }}
                >
                  <strong style={{ fontSize: "12.5px", color: "#92400E" }}>
                    Pending Role Approvals ({pendingAccessProposals.length})
                  </strong>
                  {pendingAccessProposals.map((prop) => {
                    const isSelfTarget = prop.target_entra_oid === currentPrincipalOid;
                    const isSelfOrTarget =
                      prop.proposer_entra_oid === currentPrincipalOid || isSelfTarget;
                    const cleanTargetName = cleanDisplayName(prop.target_display_name);
                    return (
                      <div
                        key={prop.proposal_id}
                        style={{
                          padding: "10px 12px",
                          borderRadius: "10px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(245, 158, 11, 0.25)",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          flexWrap: "wrap",
                          gap: "10px",
                          fontSize: "12.5px",
                        }}
                      >
                        <div>
                          <div>
                            <strong>{cleanTargetName}</strong> ({prop.target_upn}) ·{" "}
                            <span style={{ color: "#0071E3", fontWeight: 600 }}>
                              {humanizeRole(prop.requested_role_code)}
                            </span>
                            {prop.is_external_guest && (
                              <span
                                style={{
                                  marginLeft: "6px",
                                  padding: "2px 7px",
                                  borderRadius: "999px",
                                  fontSize: "10.5px",
                                  fontWeight: 600,
                                  background: "#FEF3C7",
                                  color: "#92400E",
                                }}
                              >
                                External Guest
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
                            Proposed by {cleanDisplayName(prop.proposer_display_name)} · {prop.justification}
                          </div>
                        </div>

                        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                          {canGovernOps && !isSelfTarget && (
                            <button
                              type="button"
                              data-testid={`activate-legacy-proposal-${prop.proposal_id}`}
                              class="ap-btn ap-btn-primary ap-btn-sm"
                              disabled={busy}
                              onClick={() => {
                                void onGrantUserRole({
                                  target_entra_oid: prop.target_entra_oid,
                                  target_display_name: cleanTargetName,
                                  target_upn: prop.target_upn,
                                  role_code: prop.requested_role_code,
                                  confirm_external_guest: prop.is_external_guest,
                                  justification:
                                    prop.justification ||
                                    `Activated ${humanizeRole(prop.requested_role_code)} access via Control Plane.`,
                                  enroll_in_routing_roster: false,
                                  is_senior_reviewer: false,
                                  max_wip_cap: 8,
                                  specialty_families: [],
                                });
                              }}
                            >
                              Activate Now
                            </button>
                          )}
                          {!isSelfOrTarget && (
                            <button
                              type="button"
                              data-testid={`countersign-user-proposal-${prop.proposal_id}`}
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              disabled={busy}
                              onClick={() => onCountersignAccessProposal(prop.proposal_id)}
                            >
                              Countersign &amp; Activate
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Unified Hairline Team & Routing Roster */}
              {unifiedTeamMembers.length === 0 ? (
                <div
                  style={{
                    padding: "18px",
                    borderRadius: "12px",
                    background: "#FBFBFD",
                    border: "1px solid rgba(0,0,0,0.06)",
                    fontSize: "13px",
                    color: "#6E6E73",
                  }}
                >
                  No onboarded team members found. Click <strong>+ Add Team Member</strong> to search your corporate
                  directory.
                </div>
              ) : (
                <div class="ap-list" data-testid="team-and-routing-hairline-list">
                  {unifiedTeamMembers.map((member) => {
                    const routing = member.routing;
                    return (
                      <div key={member.oid} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                        <div style={{ display: "flex", flexDirection: "column", gap: "3px", minWidth: "210px" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                            <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>
                              {cleanDisplayName(member.displayName)}
                              {member.oid === currentPrincipalOid ? " (You)" : ""}
                            </strong>
                            {member.isExternalGuest && (
                              <span
                                style={{
                                  padding: "2px 8px",
                                  borderRadius: "999px",
                                  fontSize: "10.5px",
                                  fontWeight: 600,
                                  background: "#FEF3C7",
                                  color: "#92400E",
                                }}
                              >
                                External Guest
                              </span>
                            )}
                            {routing?.is_senior_reviewer && (
                              <span
                                style={{
                                  padding: "2px 8px",
                                  borderRadius: "999px",
                                  fontSize: "10.5px",
                                  fontWeight: 600,
                                  background: "#EBF5FF",
                                  color: "#0071E3",
                                }}
                              >
                                Senior Reviewer
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: "12px", color: "#6E6E73" }}>
                            {member.upn ? `${member.upn} · ` : ""}
                            {member.roles.map(humanizeRole).join(" · ")}
                          </div>
                          {routing && (
                            <div class="ap-tabular" style={{ fontSize: "11.5px", color: "#424245" }}>
                              WIP Cap: <strong>{routing.max_wip_cap}</strong> cases
                              {(routing.specialties ?? []).length > 0
                                ? ` · Specialties: ${(routing.specialties ?? []).join(", ")}`
                                : " · All Instrument Families"}
                            </div>
                          )}
                        </div>

                        <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                          {routing && (
                            <label
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "7px",
                                fontSize: "12px",
                                color: routing.is_available ? "#15803D" : "#B45309",
                                fontWeight: 500,
                              }}
                            >
                              <span>{routing.is_available ? "Available" : "Out of Office"}</span>
                              <button
                                type="button"
                                role="switch"
                                aria-checked={routing.is_available}
                                aria-label={`Toggle availability for ${member.displayName}`}
                                class={`ap-switch ap-switch-sm${routing.is_available ? " on" : ""}`}
                                disabled={!canGovernOps || busy}
                                onClick={() =>
                                  onUpdateRoutingMember(member.oid, {
                                    engineer_display_name: routing.engineer_display_name,
                                    is_senior_reviewer: routing.is_senior_reviewer,
                                    is_available: !routing.is_available,
                                    max_wip_cap: routing.max_wip_cap,
                                    specialties: routing.specialties ?? [],
                                  })
                                }
                              />
                            </label>
                          )}

                          {canGovernOps && routing && (
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              disabled={busy}
                              onClick={() => {
                                setEditingEngineer(routing);
                                setEditWipCap(String(routing.max_wip_cap));
                                setEditSpecialties((routing.specialties ?? []).join(", "));
                                setEditSenior(routing.is_senior_reviewer);
                              }}
                            >
                              Routing Settings
                            </button>
                          )}

                          {canGovernOps && member.oid !== currentPrincipalOid && (
                            <>
                              {GOVERNABLE_ROLES.some((r) => !member.roles.includes(r)) && (
                                <button
                                  type="button"
                                  data-testid={`add-role-member-btn-${member.oid}`}
                                  class="ap-btn ap-btn-ghost ap-btn-sm"
                                  disabled={busy}
                                  onClick={() => {
                                    const cleanName = cleanDisplayName(member.displayName);
                                    const cand: DirectoryUserCandidateDto = {
                                      entra_tid: "",
                                      entra_oid: member.oid,
                                      display_name: cleanName,
                                      upn: member.upn || member.oid,
                                      mail: member.upn && !member.upn.toUpperCase().includes("#EXT#") ? member.upn : null,
                                      account_enabled: null,
                                      account_kind: member.isExternalGuest ? "EXTERNAL_GUEST" : "MEMBER",
                                      onboarding_state: "ACTIVE",
                                      active_roles: member.roles,
                                    };
                                    setSelectedCandidate(cand);
                                    setDirQuery(cleanName);
                                    setSelectedRole(pickFirstUnassignedRole(member.roles));
                                    setGuestConfirmed(false);
                                    setGrantJustification("");
                                    setDirDropdownOpen(false);
                                    setAddMemberOpen(true);
                                  }}
                                >
                                  + Role
                                </button>
                              )}
                              <button
                                type="button"
                                data-testid={`revoke-user-btn-${member.oid}`}
                                class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                                disabled={busy}
                                onClick={() => {
                                  setRevokeTarget({
                                    oid: member.oid,
                                    displayName: cleanDisplayName(member.displayName),
                                    roles: member.roles,
                                  });
                                  setSelectedRevokeRoles(member.roles);
                                  setSuspendAllRevoke(true);
                                  setRevokeReason("");
                                  setContinuityOverride("");
                                }}
                              >
                                Revoke Access
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {revokedOnlyMembers.length > 0 && (
                <div
                  data-testid="revoked-team-members-list"
                  style={{
                    padding: "14px",
                    borderRadius: "12px",
                    background: "#F5F5F7",
                    border: "1px solid rgba(0,0,0,0.06)",
                    display: "flex",
                    flexDirection: "column",
                    gap: "10px",
                  }}
                >
                  <div style={{ fontSize: "12px", fontWeight: 600, color: "#424245" }}>
                    Revoked Access ({revokedOnlyMembers.length}) · Re-grant required before sign-in
                  </div>
                  {revokedOnlyMembers.map((rev) => {
                    const cleanName = cleanDisplayName(rev.displayName);
                    return (
                      <div
                        key={rev.oid}
                        style={{
                          padding: "10px 12px",
                          borderRadius: "10px",
                          background: "#FFFFFF",
                          border: "1px solid rgba(0,0,0,0.06)",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          flexWrap: "wrap",
                          gap: "10px",
                        }}
                      >
                        <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                            <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>{cleanName}</strong>
                            <span
                              style={{
                                padding: "2px 8px",
                                borderRadius: "999px",
                                fontSize: "10.5px",
                                fontWeight: 600,
                                background: "#FEE2E2",
                                color: "#B91C1C",
                              }}
                            >
                              Revoked
                            </span>
                            {rev.isExternalGuest && (
                              <span
                                style={{
                                  padding: "2px 8px",
                                  borderRadius: "999px",
                                  fontSize: "10.5px",
                                  fontWeight: 600,
                                  background: "#FEF3C7",
                                  color: "#92400E",
                                }}
                              >
                                External Guest
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                            {rev.upn ? `${rev.upn} · ` : ""}Previous roles:{" "}
                            {rev.revokedRoles.map(humanizeRole).join(" · ")}
                          </div>
                        </div>
                        {canGovernOps && rev.oid !== currentPrincipalOid && (
                          <button
                            type="button"
                            data-testid={`regrant-user-btn-${rev.oid}`}
                            class="ap-btn ap-btn-primary ap-btn-sm"
                            disabled={busy}
                            onClick={() => {
                              const cand: DirectoryUserCandidateDto = {
                                entra_tid: "",
                                entra_oid: rev.oid,
                                display_name: cleanName,
                                upn: rev.upn,
                                mail: rev.upn && !rev.upn.toUpperCase().includes("#EXT#") ? rev.upn : null,
                                account_enabled: null,
                                account_kind: rev.isExternalGuest ? "EXTERNAL_GUEST" : "MEMBER",
                                onboarding_state: "REVOKED",
                                active_roles: [],
                              };
                              setSelectedCandidate(cand);
                              setDirQuery(cleanName);
                              setSelectedRole(rev.revokedRoles[0] ?? "QUOTATION_ENGINEER");
                              setGuestConfirmed(false);
                              setGrantJustification("");
                              setDirDropdownOpen(false);
                              setAddMemberOpen(true);
                            }}
                          >
                            Re-Grant Access
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          )}

          {activeSection === "WATCHED_FOLDERS" && (
            <>
              <section
                class="ap-card"
                data-testid="control-plane-watched-folders-card"
                style={{ padding: "22px", display: "flex", flexDirection: "column", gap: "16px" }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    flexWrap: "wrap",
                    gap: "12px",
                  }}
                >
                  <div>
                    <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
                      Watched Folders
                    </h2>
                    <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                      Automated Windows folder connections syncing incoming enquiries and product brochures.
                    </p>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      data-testid="download-sync-kit-btn"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={onDownloadSyncKit}
                    >
                      Download Sync Kit
                    </button>
                    {canGovernOps && (
                      <button
                        type="button"
                        data-testid="open-connect-watched-folder-btn"
                        class="ap-btn ap-btn-primary ap-btn-sm"
                        onClick={() => setConnectFolderOpen(true)}
                      >
                        + Connect Watched Folder
                      </button>
                    )}
                  </div>
                </div>

                {watchedFolders.length === 0 ? (
                  <div
                    style={{
                      padding: "16px",
                      borderRadius: "12px",
                      background: "#FBFBFD",
                      border: "1px solid rgba(0,0,0,0.06)",
                      fontSize: "13px",
                      color: "#6E6E73",
                    }}
                  >
                    No watched folders connected yet. Download the Sync Kit or click{" "}
                    <strong>+ Connect Watched Folder</strong> to register a server folder.
                  </div>
                ) : (
                  <div class="ap-list">
                    {watchedFolders.map((wf) => {
                      const isActive = wf.status === "ACTIVE";
                      const isRevoked = wf.status === "REVOKED";
                      return (
                        <div key={wf.daemon_id} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                          <div style={{ display: "flex", flexDirection: "column", gap: "3px" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                              <span
                                class={`ap-dot ${
                                  isActive ? "ap-dot-green" : isRevoked ? "ap-dot-red" : "ap-dot-amber"
                                }`}
                              />
                              <strong style={{ fontSize: "13.5px", color: "#1D1D1F" }}>{wf.daemon_name}</strong>
                              <span
                                style={{
                                  padding: "2px 8px",
                                  borderRadius: "999px",
                                  fontSize: "11px",
                                  fontWeight: 600,
                                  background: isActive ? "#E8F8EE" : isRevoked ? "#FEF2F2" : "#FEF3C7",
                                  color: isActive ? "#15803D" : isRevoked ? "#D70015" : "#92400E",
                                }}
                              >
                                {isActive ? "Active" : isRevoked ? "Revoked" : "Paused"}
                              </span>
                            </div>
                            <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73" }}>
                              {wf.daemon_mode === "SUPPLY_SYNC" ? "Product Catalogs" : "Customer Enquiries"} · Folder:{" "}
                              <strong>{wf.allowed_watch_root_hint || "Configured on Host"}</strong> · Rate Limit:{" "}
                              {wf.max_files_per_hour} files/hr
                            </div>
                          </div>

                          <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                            <button
                              type="button"
                              class="ap-btn ap-btn-ghost ap-btn-sm"
                              disabled={busy}
                              onClick={() => onInspectFolderRuns(wf.daemon_id, wf.daemon_name)}
                            >
                              Activity
                            </button>
                            {canGovernOps && !isRevoked && (
                              <>
                                <button
                                  type="button"
                                  class="ap-btn ap-btn-ghost ap-btn-sm"
                                  disabled={busy}
                                  onClick={() => onToggleWatchedFolderPause(wf.daemon_id, !isActive)}
                                >
                                  {isActive ? "Pause" : "Resume"}
                                </button>
                                <button
                                  type="button"
                                  class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                                  disabled={busy}
                                  onClick={() => onRevokeWatchedFolder(wf.daemon_id)}
                                >
                                  Revoke
                                </button>
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {selectedFolderRuns && (
                  <div
                    style={{
                      padding: "12px 14px",
                      borderRadius: "12px",
                      background: "#F5F5F7",
                      fontSize: "12px",
                      display: "flex",
                      flexDirection: "column",
                      gap: "6px",
                    }}
                  >
                    <strong>Recent Sync Runs · {selectedFolderRuns.daemonName}</strong>
                    {selectedFolderRuns.runs.length === 0 ? (
                      <span style={{ color: "#6E6E73" }}>No sync runs reported yet.</span>
                    ) : (
                      selectedFolderRuns.runs.slice(0, 5).map((r) => (
                        <div key={r.run_id} class="ap-tabular" style={{ color: "#424245" }}>
                          <strong
                            style={{
                              color:
                                r.run_status === "OK" || r.run_status === "COMPLETED" ? "#15803D" : "#D70015",
                            }}
                          >
                            {r.run_status === "OK" || r.run_status === "COMPLETED" ? "Completed" : "Warning"}
                          </strong>{" "}
                          · Scanned {r.files_scanned} · Uploaded {r.files_uploaded} · Quarantined{" "}
                          {r.files_quarantined} · Errors {r.error_count}
                        </div>
                      ))
                    )}
                  </div>
                )}
              </section>

              {/* Failed Files (Dead-Letter) Card: Rendered ONLY when failed uploads exist */}
              {deadLetters.length > 0 && (
                <section
                  class="ap-card ap-card-amber"
                  data-testid="watched-folders-dead-letter-card"
                  style={{ padding: "20px", display: "flex", flexDirection: "column", gap: "12px" }}
                >
                  <div>
                    <h3 style={{ margin: 0, fontSize: "15px", fontWeight: 600, color: "#92400E" }}>
                      Failed Files ({deadLetters.length})
                    </h3>
                    <p style={{ margin: "3px 0 0 0", fontSize: "12px", color: "#6E6E73" }}>
                      Files rejected or quarantined during folder sync that need operator review.
                    </p>
                  </div>
                  <div class="ap-list">
                    {deadLetters.map((dl) => (
                      <div key={dl.dead_letter_id} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                        <div style={{ fontSize: "12.5px" }}>
                          <strong>{dl.relative_path || "Unlabeled File"}</strong>
                          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
                            {dl.error_detail || dl.error_code}
                          </div>
                        </div>
                        {canGovernOps && dl.resolved_status === "OPEN" && (
                          <button
                            type="button"
                            class="ap-btn ap-btn-ghost ap-btn-sm"
                            disabled={busy}
                            onClick={() => onDismissDeadLetter(dl.dead_letter_id)}
                          >
                            Dismiss
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}

          {activeSection === "SAFETY_AUTONOMY" && (
            <section
              class="ap-card"
              data-testid="control-plane-safety-autonomy-card"
              style={{ padding: "22px", display: "flex", flexDirection: "column", gap: "20px" }}
            >
              <div>
                <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
                  Safety &amp; Autonomy Controls
                </h2>
                <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                  Immediate operational brakes for quoting assistance, catalog compilation, and open-offer recalls.
                </p>
              </div>

              {/* 1. Hold Autonomous Quoting */}
              <div
                style={{
                  padding: "16px",
                  borderRadius: "12px",
                  background: demandHoldEngaged ? "#FEF2F2" : "#F5F5F7",
                  border: `1px solid ${demandHoldEngaged ? "rgba(215, 0, 21, 0.22)" : "rgba(0,0,0,0.06)"}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: "12px",
                }}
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
                    <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>Hold Autonomous Quoting</strong>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                      {demandHoldEngaged
                        ? `Autonomous drafting held — ${demandAutonomy?.kill_switch_reason || "Manual review enforced"}`
                        : "Supervised human issuance active — AI prepares cited drafts for engineer sign-off."}
                    </div>
                  </div>

                  {canGovernOps && demandAutonomy && (
                    <button
                      type="button"
                      data-testid="toggle-quoting-hold-btn"
                      class={
                        demandHoldEngaged
                          ? "ap-btn ap-btn-primary ap-btn-sm"
                          : "ap-btn ap-btn-danger-ghost ap-btn-sm"
                      }
                      disabled={busy}
                      onClick={() =>
                        onMutateDemandAutonomy({
                          actionKind: demandHoldEngaged ? "KILL_SWITCH_RELEASED" : "KILL_SWITCH_ENGAGED",
                          newAutonomyTier: demandHoldEngaged ? autonomyTierDraft : "MANUAL_ONLY_T0",
                          newNurseryStage: nurseryDraft,
                          emergencyKillSwitchEngaged: !demandHoldEngaged,
                          reasonText:
                            autonomyNote.trim() ||
                            (demandHoldEngaged
                              ? "Resumed supervised quoting assistance after safety check."
                              : "Placed autonomous quoting assistance on manual hold."),
                        })
                      }
                    >
                      {demandHoldEngaged ? "Resume Quoting Assistance" : "Hold Autonomous Quoting"}
                    </button>
                  )}
                </div>

                {canGovernOps && demandAutonomy && (
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                    <select
                      aria-label="Quoting assistance level"
                      class="ap-select"
                      value={autonomyTierDraft}
                      disabled={busy}
                      onChange={(e) =>
                        setAutonomyTierDraft((e.target as HTMLSelectElement).value as QuoteAutonomyTier)
                      }
                      style={{ background: "#FFFFFF", fontSize: "12.5px" }}
                    >
                      <option value="MANUAL_ONLY_T0">Manual Engineer Entry Only</option>
                      <option value="ASSISTED_DRAFT_T1">Assisted Drafts with Citations</option>
                      <option value="SUPERVISED_AUTOPILOT_T2">Supervised Co-Pilot (Human Sign-Off)</option>
                    </select>

                    <select
                      aria-label="Rollout stage"
                      class="ap-select"
                      value={nurseryDraft}
                      disabled={busy}
                      onChange={(e) =>
                        setNurseryDraft((e.target as HTMLSelectElement).value as NurseryRolloutStage)
                      }
                      style={{ background: "#FFFFFF", fontSize: "12.5px" }}
                    >
                      <option value="SHADOW_OBSERVATION_ONLY">Observation Shadow</option>
                      <option value="CANARY_ASSISTED_PILOT">Guided Pilot</option>
                      <option value="GRADUATED_CO_PILOT">Full Co-Pilot</option>
                    </select>

                    <input
                      type="text"
                      class="ap-input"
                      placeholder="Audit note for policy change…"
                      value={autonomyNote}
                      disabled={busy}
                      onInput={(e) => setAutonomyNote((e.target as HTMLInputElement).value)}
                      style={{ flex: "1 1 180px", background: "#FFFFFF", fontSize: "12.5px" }}
                    />

                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={() =>
                        onMutateDemandAutonomy({
                          actionKind:
                            autonomyTierDraft !== demandAutonomy.configured_autonomy_tier
                              ? "AUTONOMY_TIER_CHANGED"
                              : "NURSERY_STAGE_CHANGED",
                          newAutonomyTier: autonomyTierDraft,
                          newNurseryStage: nurseryDraft,
                          emergencyKillSwitchEngaged: demandAutonomy.emergency_kill_switch_engaged,
                          reasonText:
                            autonomyNote.trim() || "Updated quoting assistance level from Control Plane.",
                        })
                      }
                    >
                      Save Level
                    </button>
                  </div>
                )}
              </div>

              {/* 2. Pause Catalog Compilation */}
              <div
                style={{
                  padding: "16px",
                  borderRadius: "12px",
                  background: supplyBrakeEngaged ? "#FEF2F2" : "#F5F5F7",
                  border: `1px solid ${supplyBrakeEngaged ? "rgba(215, 0, 21, 0.22)" : "rgba(0,0,0,0.06)"}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: "12px",
                }}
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
                    <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>Pause Catalog Compilation</strong>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                      {supplyBrakeEngaged
                        ? `Catalog compilation paused${supplyBrakeReason ? ` — ${supplyBrakeReason}` : ""}`
                        : "Background brochure extraction and catalog compilation running normally."}
                    </div>
                  </div>

                  {(canGovernOps || canPauseCatalogCompilation) && (
                    <button
                      type="button"
                      data-testid="toggle-catalog-compilation-pause-btn"
                      class={
                        supplyBrakeEngaged
                          ? "ap-btn ap-btn-primary ap-btn-sm"
                          : "ap-btn ap-btn-danger-ghost ap-btn-sm"
                      }
                      disabled={busy || Boolean(pauseWall1Violation)}
                      onClick={() =>
                        onToggleSupplyCompilationPause({
                          engaged: !supplyBrakeEngaged,
                          reasonCode: pauseReasonCode,
                          rationale:
                            pauseNote.trim() ||
                            (supplyBrakeEngaged
                              ? "Resumed catalog compilation after operator review."
                              : "Paused catalog compilation from Control Plane."),
                        })
                      }
                    >
                      {supplyBrakeEngaged ? "Resume Catalog Compilation" : "Pause Catalog Compilation"}
                    </button>
                  )}
                </div>

                {pauseWall1Violation && (
                  <div
                    role="alert"
                    style={{
                      padding: "8px 12px",
                      borderRadius: "8px",
                      background: "#FEF2F2",
                      color: "#B91C1C",
                      fontSize: "12px",
                    }}
                  >
                    {pauseWall1Violation}
                  </div>
                )}

                {canGovernOps && (
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                    <select
                      aria-label="Compilation pause category"
                      class="ap-select"
                      value={pauseReasonCode}
                      disabled={busy}
                      onChange={(e) => setPauseReasonCode((e.target as HTMLSelectElement).value)}
                      style={{ background: "#FFFFFF", fontSize: "12.5px" }}
                    >
                      {COMPILATION_PAUSE_REASONS.map((r) => (
                        <option key={r.code} value={r.code}>
                          {r.label}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      class="ap-input"
                      placeholder="Optional maintenance or audit note…"
                      value={pauseNote}
                      disabled={busy}
                      onInput={(e) => setPauseNote((e.target as HTMLInputElement).value)}
                      style={{ flex: "1 1 220px", background: "#FFFFFF", fontSize: "12.5px" }}
                    />
                  </div>
                )}
              </div>

              {/* 3. 120-Day Open-Offer Recall Radar (`data-testid="recall-radar-120d-banner"`) */}
              <div
                data-testid="recall-radar-120d-banner"
                style={{
                  padding: "16px",
                  borderRadius: "12px",
                  background: recallItems.length > 0 ? "#FFFDF5" : "#F5F5F7",
                  border: `1px solid ${recallItems.length > 0 ? "#FDE68A" : "rgba(0,0,0,0.06)"}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: "10px",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "8px",
                  }}
                >
                  <div>
                    <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                      {recallWindowDays}-Day Open-Offer Recall Radar
                    </strong>
                    <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                      Tracks issued customer offers within their validity window if a catalog epoch receives a safety
                      recall.
                    </div>
                  </div>
                  <span
                    style={{
                      padding: "3px 10px",
                      borderRadius: "999px",
                      fontSize: "11.5px",
                      fontWeight: 600,
                      background: recallItems.length > 0 ? "#FEF3C7" : "#E8F8EE",
                      color: recallItems.length > 0 ? "#92400E" : "#15803D",
                    }}
                  >
                    {recallItems.length > 0 ? `${recallItems.length} Impacted Offer(s)` : "All Open Offers Clear"}
                  </span>
                </div>

                {recallItems.length > 0 && (
                  <div class="ap-list">
                    {recallItems.map((item) => (
                      <div
                        key={`${item.quote_case_uuid}-${item.revision_label}`}
                        class="ap-list-row"
                        style={{ flexWrap: "wrap" }}
                      >
                        <div style={{ fontSize: "12.5px" }}>
                          <strong>{item.external_case_ref}</strong> (Revision {item.revision_label}) · Issued{" "}
                          {item.days_since_issuance} days ago
                          {item.affected_spec_group_ids.length > 0 && (
                            <div style={{ fontSize: "11.5px", color: "#92400E", marginTop: "2px" }}>
                              Affected items: {item.affected_spec_group_ids.join(", ")}
                            </div>
                          )}
                        </div>
                        <button
                          type="button"
                          class="ap-btn ap-btn-primary ap-btn-sm"
                          onClick={() => onOpenQuoteRevision(item.quote_case_uuid, item.revision_label)}
                        >
                          Open Quote
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          )}

          {activeSection === "ACTIVITY_COMPLIANCE" && (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              {/* Conditional Break-Glass Prompt Diagnostic Banner (Rendered ONLY when > 0 events) */}
              {breakGlassEvents.length > 0 && (
                <section
                  class="ap-card ap-card-amber"
                  data-testid="break-glass-diagnostic-transparency-banner"
                  style={{
                    padding: "16px 20px",
                    background: "#FFFBEB",
                    display: "flex",
                    flexDirection: "column",
                    gap: "6px",
                  }}
                >
                  <strong style={{ fontSize: "13.5px", color: "#92400E" }}>
                    Support Diagnostic Transparency Notice ({breakGlassEvents.length} event
                    {breakGlassEvents.length === 1 ? "" : "s"})
                  </strong>
                  <div style={{ fontSize: "12.5px", color: "#78350F" }}>
                    An authorized diagnostics engineer inspected redacted AI prompt witnesses under 15-minute step-up
                    verification. Every inspection is permanently sealed in the cryptographic audit timeline below.
                  </div>
                </section>
              )}

              <section
                class="ap-card"
                data-testid="control-plane-activity-compliance-card"
                style={{ padding: "22px", display: "flex", flexDirection: "column", gap: "16px" }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    flexWrap: "wrap",
                    gap: "12px",
                  }}
                >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600, color: "#1D1D1F" }}>
                        Cryptographic Audit Timeline
                      </h2>
                      {wormAudit && (
                        <span
                          style={{
                            padding: "3px 10px",
                            borderRadius: "999px",
                            fontSize: "11.5px",
                            fontWeight: 600,
                            background: wormAudit.chain_valid ? "#E8F8EE" : "#FEF2F2",
                            color: wormAudit.chain_valid ? "#15803D" : "#D70015",
                          }}
                        >
                          {wormAudit.chain_valid
                            ? `Ed25519 Verified (${wormAudit.checked_row_count} events)`
                            : "Chain Verification Required"}
                        </span>
                      )}
                    </div>
                    <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                      3-year tamper-evident legal-hold ledger across catalog releases, user access, and budget actions.
                    </p>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      data-testid="verify-audit-chain-btn"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={onVerifyAuditChain}
                    >
                      Verify Audit Chain
                    </button>
                    <button
                      type="button"
                      data-testid="open-signing-keys-sheet-btn"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      onClick={onOpenSigningKeys}
                    >
                      <span>Signing Keys</span>
                      <ChevronRightIcon size={12} />
                    </button>
                  </div>
                </div>

                {offlineVerifyResult && (
                  <div
                    class="ap-tabular"
                    style={{
                      padding: "10px 14px",
                      borderRadius: "10px",
                      background: offlineVerifyResult.chain_valid ? "#E8F8EE" : "#FEF2F2",
                      color: offlineVerifyResult.chain_valid ? "#15803D" : "#D70015",
                      fontSize: "12.5px",
                      fontWeight: 500,
                    }}
                  >
                    {offlineVerifyResult.chain_valid
                      ? `Independent Ed25519 chain verification passed across ${offlineVerifyResult.checked_row_count} sealed events.`
                      : "Signature mismatch detected during audit verification."}
                  </div>
                )}

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <select
                      aria-label="Filter audit timeline"
                      class="ap-select"
                      value={wormEventFilter}
                      onChange={(e) => onChangeWormFilter((e.target as HTMLSelectElement).value)}
                      style={{ background: "#FFFFFF", fontSize: "12.5px" }}
                    >
                      <option value="ALL">All Audit Events</option>
                      <option value="EPOCH_WORM_SEALED">Catalog Epoch Sealed</option>
                      <option value="USER_ACCESS_ROLE_GRANTED">Team Access Granted</option>
                      <option value="USER_ACCESS_REVOKED">Team Access Revoked</option>
                      <option value="NORMATIVE_PACK_RELEASE_SEALED">Standards Pack Sealed</option>
                      <option value="FINOPS_ENVELOPE_TOPUP">Spend Ceiling Adjusted</option>
                      <option value="COHORT_MANIFEST_RATIFIED">Catalog Cohort Published</option>
                    </select>
                    <input
                      type="search"
                      data-search-input="true"
                      class="ap-input"
                      value={wormSearchQuery}
                      placeholder="Search actor or event… (/)"
                      onInput={(e) => onChangeWormSearch((e.target as HTMLInputElement).value)}
                      style={{ width: "min(240px, 100%)", background: "#FFFFFF", fontSize: "12.5px" }}
                    />
                  </div>
                  <span class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73" }}>
                    {wormLoading
                      ? "Loading audit timeline…"
                      : `${wormAudit?.pins.length ?? 0} event(s) displayed`}
                  </span>
                </div>

                {!wormAudit || wormAudit.pins.length === 0 ? (
                  <div
                    style={{
                      padding: "18px",
                      borderRadius: "12px",
                      background: "#FBFBFD",
                      border: "1px solid rgba(0,0,0,0.06)",
                      fontSize: "13px",
                      color: "#6E6E73",
                    }}
                  >
                    No cryptographic audit events match the current filter.
                  </div>
                ) : (
                  <div class="ap-list">
                    {wormAudit.pins.map((pin: WormGovernancePinDto) => {
                      const expanded = expandedEventId === pin.event_id;
                      const pinSummary = summarizeWormPinActionAndTarget(pin);
                      return (
                        <div
                          key={pin.event_id}
                          style={{
                            borderTop: "1px solid var(--ap-hairline)",
                          }}
                        >
                          <button
                            type="button"
                            onClick={() => setExpandedEventId(expanded ? null : pin.event_id)}
                            style={{
                              width: "100%",
                              border: "none",
                              background: expanded ? "#FBFBFD" : "#FFFFFF",
                              padding: "12px 16px",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              gap: "12px",
                              flexWrap: "wrap",
                              cursor: "pointer",
                              textAlign: "left",
                              fontFamily: "var(--ap-font)",
                            }}
                          >
                            <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                              <div style={{ fontSize: "13.5px", fontWeight: 600, color: "#1D1D1F" }}>
                                {pinSummary.title}
                              </div>
                              {pinSummary.targetSummary && (
                                <div
                                  data-testid="worm-pin-target-summary"
                                  style={{ fontSize: "12px", color: "#334155", fontWeight: 500 }}
                                >
                                  {pinSummary.targetSummary}
                                </div>
                              )}
                              <div style={{ fontSize: "12px", color: "#6E6E73" }}>
                                {pin.actor_display_snapshot} ({pin.roles_exercised.map(humanizeRole).join(" · ")}) ·{" "}
                                <span class="ap-tabular">{formatShortTimestamp(pin.recorded_at_utc)}</span>
                              </div>
                            </div>

                            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                              <span
                                style={{
                                  padding: "2px 9px",
                                  borderRadius: "999px",
                                  fontSize: "11px",
                                  fontWeight: 600,
                                  background: pin.signature_verified ? "#E8F8EE" : "#FEF2F2",
                                  color: pin.signature_verified ? "#15803D" : "#D70015",
                                }}
                              >
                                {pin.signature_verified ? "Verified Seal" : "Invalid Seal"}
                              </span>
                              <span class={`ap-chevron${expanded ? " open" : ""}`} style={{ color: "#86868B" }}>
                                <ChevronRightIcon size={13} />
                              </span>
                            </div>
                          </button>

                          {expanded && (
                            <div
                              class="ap-tabular"
                              style={{
                                padding: "10px 16px 14px 16px",
                                background: "#F5F5F7",
                                fontSize: "11.5px",
                                color: "#424245",
                                display: "grid",
                                gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                                gap: "8px",
                              }}
                            >
                              <div>
                                <span style={{ color: "#6E6E73" }}>Ledger Sequence:</span>{" "}
                                <strong>#{pin.seq_id}</strong>
                              </div>
                              <div>
                                <span style={{ color: "#6E6E73" }}>Signing Key:</span>{" "}
                                <code style={{ fontFamily: "var(--ap-mono)" }}>{pin.notary_key_id}</code>
                              </div>
                              <div>
                                <span style={{ color: "#6E6E73" }}>Chain Link:</span>{" "}
                                <code style={{ fontFamily: "var(--ap-mono)" }}>
                                  {pin.prev_chain_sha256.slice(0, 10)}… → {pin.row_chain_sha256.slice(0, 10)}…
                                </code>
                              </div>
                              <div>
                                <span style={{ color: "#6E6E73" }}>Ed25519 Signature:</span>{" "}
                                <code style={{ fontFamily: "var(--ap-mono)" }}>
                                  {pin.notary_ed25519_sig_hex.slice(0, 16)}…
                                </code>
                              </div>
                              {pin.decision_payload && (
                                <div style={{ gridColumn: "1 / -1", marginTop: "4px" }}>
                                  <div style={{ color: "#6E6E73", marginBottom: "4px" }}>Raw Decision Payload:</div>
                                  <pre
                                    style={{
                                      margin: 0,
                                      padding: "8px 10px",
                                      borderRadius: "8px",
                                      background: "#FFFFFF",
                                      border: "1px solid rgba(0,0,0,0.08)",
                                      fontFamily: "var(--ap-mono)",
                                      fontSize: "11px",
                                      overflowX: "auto",
                                      whiteSpace: "pre-wrap",
                                    }}
                                  >
                                    {JSON.stringify(pin.decision_payload, null, 2)}
                                  </pre>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>
          )}
        </div>
      </div>

      {/* Slide-Over Sheet 1: + Add Team Member (`FR-01`) */}
      {addMemberOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Add Team Member"
          class="ap-sheet-backdrop"
          data-testid="add-team-member-sheet"
          onClick={() => setAddMemberOpen(false)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{
              width: "min(560px, 95vw)",
              maxHeight: "90vh",
              overflowY: "auto",
              display: "flex",
              flexDirection: "column",
              gap: "14px",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>Add Team Member</h2>
                <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
                  Choose a colleague from the dropdown or search Microsoft 365 by name or email.
                </div>
              </div>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setAddMemberOpen(false)}>
                Close
              </button>
            </div>

            {directoryError && (
              <div
                role="alert"
                data-testid="directory-search-error-banner"
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#FEF2F2",
                  border: "1px solid #FCA5A5",
                  color: "#B91C1C",
                  fontSize: "12px",
                }}
              >
                {directoryError}
              </div>
            )}

            <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: "6px" }}>
              <div
                class="ap-input"
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  padding: "4px 8px 4px 12px",
                  background: "#FFFFFF",
                }}
              >
                <span style={{ color: "#6E6E73", display: "inline-flex", flexShrink: 0 }}>
                  <SearchIcon size={14} />
                </span>
                <input
                  type="text"
                  role="combobox"
                  aria-autocomplete="list"
                  aria-expanded={dirDropdownOpen}
                  aria-controls="directory-user-listbox"
                  data-testid="directory-search-input"
                  spellcheck={false}
                  autocomplete="off"
                  placeholder="Select or search a colleague by name or email…"
                  value={dirQuery}
                  onFocus={() => {
                    if (!dirDropdownOpen) {
                      setDirDropdownOpen(true);
                      if (directoryCandidates.length === 0) {
                        onSearchDirectory(dirQuery);
                      }
                    }
                  }}
                  onInput={(e) => {
                    const next = (e.target as HTMLInputElement).value;
                    setDirQuery(next);
                    if (selectedCandidate && next !== cleanDisplayName(selectedCandidate.display_name)) {
                      setSelectedCandidate(null);
                      setGuestConfirmed(false);
                    }
                    setHighlightedIdx(0);
                    setDirDropdownOpen(true);
                    onSearchDirectory(next);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "ArrowDown") {
                      e.preventDefault();
                      setDirDropdownOpen(true);
                      setHighlightedIdx((prev) =>
                        directoryCandidates.length === 0
                          ? 0
                          : Math.min(directoryCandidates.length - 1, prev + 1)
                      );
                    } else if (e.key === "ArrowUp") {
                      e.preventDefault();
                      setHighlightedIdx((prev) => Math.max(0, prev - 1));
                    } else if (e.key === "Enter" && dirDropdownOpen && directoryCandidates.length > 0) {
                      e.preventDefault();
                      const picked = directoryCandidates[highlightedIdx] ?? directoryCandidates[0];
                      if (picked) {
                        const cleanName = cleanDisplayName(picked.display_name);
                        const merged = Array.from(
                          new Set([
                            ...(picked.active_roles ?? []),
                            ...(teamMap.get(picked.entra_oid)?.roles ?? []),
                          ])
                        );
                        setSelectedCandidate({ ...picked, display_name: cleanName });
                        setDirQuery(cleanName);
                        setSelectedRole(pickFirstUnassignedRole(merged));
                        setGuestConfirmed(false);
                        setDirDropdownOpen(false);
                      }
                    } else if (e.key === "Escape") {
                      setDirDropdownOpen(false);
                    }
                  }}
                  style={{
                    flex: 1,
                    border: "none",
                    outline: "none",
                    background: "transparent",
                    fontSize: "13px",
                    fontFamily: "var(--ap-font)",
                    color: "#1D1D1F",
                    padding: "6px 0",
                    minWidth: 0,
                  }}
                />
                {(dirQuery || selectedCandidate) && (
                  <button
                    type="button"
                    aria-label="Clear selected colleague"
                    onClick={() => {
                      setSelectedCandidate(null);
                      setDirQuery("");
                      setGuestConfirmed(false);
                      setHighlightedIdx(0);
                      setDirDropdownOpen(true);
                      onSearchDirectory("");
                    }}
                    style={{
                      border: "none",
                      background: "transparent",
                      color: "#6E6E73",
                      cursor: "pointer",
                      padding: "4px",
                      display: "inline-flex",
                      alignItems: "center",
                    }}
                  >
                    <CloseIcon size={12} />
                  </button>
                )}
                <button
                  type="button"
                  data-testid="directory-dropdown-toggle"
                  aria-label="Toggle corporate directory dropdown"
                  aria-expanded={dirDropdownOpen}
                  onClick={() => {
                    const nextOpen = !dirDropdownOpen;
                    setDirDropdownOpen(nextOpen);
                    if (nextOpen && directoryCandidates.length === 0) {
                      onSearchDirectory(dirQuery);
                    }
                  }}
                  style={{
                    border: "none",
                    background: "rgba(0,0,0,0.04)",
                    borderRadius: "6px",
                    color: "#424245",
                    cursor: "pointer",
                    padding: "5px 7px",
                    display: "inline-flex",
                    alignItems: "center",
                    transform: dirDropdownOpen ? "rotate(90deg)" : "rotate(0deg)",
                    transition: "transform 0.15s ease",
                  }}
                >
                  <ChevronRightIcon size={13} />
                </button>
              </div>

              {dirDropdownOpen && (
                <div
                  id="directory-user-listbox"
                  role="listbox"
                  aria-label="Corporate directory colleagues"
                  data-testid="directory-dropdown-listbox"
                  class="ap-list"
                  style={{
                    maxHeight: "240px",
                    overflowY: "auto",
                    background: "#FFFFFF",
                    borderRadius: "12px",
                    border: "1px solid rgba(0, 0, 0, 0.10)",
                    boxShadow: "0 8px 24px rgba(0, 0, 0, 0.08)",
                  }}
                >
                  {directorySearching && directoryCandidates.length === 0 && (
                    <div style={{ padding: "12px 14px", fontSize: "12.5px", color: "#6E6E73" }}>
                      Loading corporate directory…
                    </div>
                  )}
                  {!directorySearching && directoryCandidates.length === 0 && (
                    <div style={{ padding: "12px 14px", fontSize: "12.5px", color: "#6E6E73" }}>
                      No matching colleagues found in corporate directory.
                    </div>
                  )}
                  {directoryCandidates.map((cand, idx) => {
                    const isSelected = selectedCandidate?.entra_oid === cand.entra_oid;
                    const isHighlighted = idx === highlightedIdx;
                    const isGuest = isExternalGuestAccount(cand);
                    const isActiveMember = cand.onboarding_state === "ACTIVE" || teamMap.has(cand.entra_oid);
                    const statePill = isActiveMember
                      ? { label: "Active", bg: "#E8F8EE", fg: "#15803D" }
                      : cand.onboarding_state === "PENDING_TWO_TOUCH"
                        ? { label: "Pending", bg: "#FEF3C7", fg: "#92400E" }
                        : null;
                    return (
                      <button
                        key={cand.entra_oid}
                        type="button"
                        role="option"
                        aria-selected={isSelected}
                        onMouseEnter={() => setHighlightedIdx(idx)}
                        onClick={() => {
                          const cleanName = cleanDisplayName(cand.display_name);
                          const merged = Array.from(
                            new Set([
                              ...(cand.active_roles ?? []),
                              ...(teamMap.get(cand.entra_oid)?.roles ?? []),
                            ])
                          );
                          setSelectedCandidate({ ...cand, display_name: cleanName });
                          setDirQuery(cleanName);
                          setSelectedRole(pickFirstUnassignedRole(merged));
                          setGuestConfirmed(false);
                          setDirDropdownOpen(false);
                        }}
                        style={{
                          width: "100%",
                          border: "none",
                          background: isSelected
                            ? "rgba(0, 113, 227, 0.10)"
                            : isHighlighted
                              ? "#F5F5F7"
                              : "#FFFFFF",
                          padding: "10px 14px",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: "10px",
                          textAlign: "left",
                          cursor: "pointer",
                          borderTop: idx === 0 ? "none" : "1px solid var(--ap-hairline)",
                          fontFamily: "var(--ap-font)",
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: "13px", fontWeight: 600, color: "#1D1D1F" }}>
                            {cleanDisplayName(cand.display_name)}
                          </div>
                          <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                            {cand.mail || cand.upn}
                          </div>
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: "6px", flexShrink: 0 }}>
                          {statePill && (
                            <span
                              style={{
                                padding: "2px 8px",
                                borderRadius: "999px",
                                fontSize: "10.5px",
                                fontWeight: 600,
                                background: statePill.bg,
                                color: statePill.fg,
                              }}
                            >
                              {statePill.label}
                            </span>
                          )}
                          <span
                            style={{
                              padding: "2px 8px",
                              borderRadius: "999px",
                              fontSize: "10.5px",
                              fontWeight: 600,
                              background: isGuest ? "#FEF3C7" : "#F5F5F7",
                              color: isGuest ? "#92400E" : "#424245",
                            }}
                          >
                            {isGuest ? "External Guest" : "Member"}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                  {directorySearching && directoryCandidates.length > 0 && (
                    <div
                      style={{
                        padding: "7px 14px",
                        fontSize: "11.5px",
                        color: "#6E6E73",
                        borderTop: "1px solid var(--ap-hairline)",
                        background: "#FAFAFA",
                      }}
                    >
                      Updating directory results…
                    </div>
                  )}
                </div>
              )}
            </div>

            {selectedCandidate && (
              <div
                style={{
                  padding: "12px 14px",
                  borderRadius: "12px",
                  background: "#F5F5F7",
                  display: "flex",
                  flexDirection: "column",
                  gap: "10px",
                }}
              >
                <div style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12.5px" }}>
                  <div>
                    Selected: <strong>{cleanDisplayName(selectedCandidate.display_name)}</strong>{" "}
                    <span style={{ color: "#424245" }}>({selectedCandidate.mail || selectedCandidate.upn})</span>
                  </div>
                  {selectedCandidate.mail && selectedCandidate.mail !== selectedCandidate.upn && (
                    <div style={{ fontSize: "11px", color: "#6E6E73" }}>{selectedCandidate.upn}</div>
                  )}
                  {selectedCandidate.account_enabled === null && (
                    <div data-testid="grant-account-status-not-checked" style={{ fontSize: "11.5px", color: "#92400E" }}>
                      Account status not checked. Confirm in Entra that this account is still enabled before granting.
                    </div>
                  )}
                  {selectedCandidate.account_enabled === false && (
                    <div data-testid="grant-account-status-disabled" style={{ fontSize: "11.5px", color: "#B91C1C", fontWeight: 500 }}>
                      This account is disabled in Entra.
                    </div>
                  )}
                  {selectedActiveRoles.length > 0 && (
                    <div style={{ fontSize: "11.5px", color: "#15803D", fontWeight: 500 }}>
                      Already active: {selectedActiveRoles.map(humanizeRole).join(" · ")}
                    </div>
                  )}
                  {selectedPendingRoles.length > 0 && (
                    <div style={{ fontSize: "11.5px", color: "#92400E" }}>
                      Pending proposal: {selectedPendingRoles.map(humanizeRole).join(" · ")}
                    </div>
                  )}
                </div>

                {selectedIsGuest && (
                  <label
                    data-testid="external-guest-confirm-banner"
                    style={{
                      padding: "10px 12px",
                      borderRadius: "10px",
                      background: "#FEF3C7",
                      border: "1px solid #F59E0B",
                      color: "#92400E",
                      fontSize: "12px",
                      display: "flex",
                      alignItems: "flex-start",
                      gap: "8px",
                      cursor: "pointer",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={guestConfirmed}
                      onChange={(e) => setGuestConfirmed((e.target as HTMLInputElement).checked)}
                      style={{ marginTop: "2px" }}
                    />
                    <span>
                      <strong>External Guest Account:</strong> I confirm this external contractor is authorized to
                      access tenant engineering data.
                    </span>
                  </label>
                )}

                <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
                  <span style={{ fontWeight: 600, color: "#424245" }}>Role Assignment</span>
                  <select
                    aria-label="Workbench role to grant"
                    class="ap-select"
                    value={selectedRole}
                    onChange={(e) => setSelectedRole((e.target as HTMLSelectElement).value as SystemRoleCode)}
                    style={{ background: "#FFFFFF" }}
                  >
                    {GOVERNABLE_ROLES.map((rc) => {
                      const alreadyActive = selectedActiveRoles.includes(rc);
                      return (
                        <option key={rc} value={rc} disabled={alreadyActive}>
                          {humanizeRole(rc)}
                          {alreadyActive ? " (Already Active)" : ""}
                        </option>
                      );
                    })}
                  </select>
                </label>

                {selectedRole === "QUOTATION_ENGINEER" && (
                  <div
                    style={{
                      padding: "10px 12px",
                      borderRadius: "10px",
                      background: "#FFFFFF",
                      border: "1px solid rgba(0,0,0,0.07)",
                      display: "flex",
                      flexDirection: "column",
                      gap: "10px",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: "12.5px", fontWeight: 600 }}>
                        Also add to RFQ Routing Roster
                      </span>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={enrollInRouting}
                        data-testid="enroll-in-routing-roster-toggle"
                        class={`ap-switch ap-switch-sm${enrollInRouting ? " on" : ""}`}
                        onClick={() => setEnrollInRouting((v) => !v)}
                      />
                    </div>

                    {enrollInRouting && (
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
                        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11.5px" }}>
                          <span>Max Active RFQs (1–50)</span>
                          <input
                            type="number"
                            min={1}
                            max={50}
                            class="ap-input ap-tabular"
                            value={grantMaxWip}
                            onInput={(e) => setGrantMaxWip((e.target as HTMLInputElement).value)}
                          />
                        </label>
                        <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11.5px" }}>
                          <span>Instrument Specialties</span>
                          <input
                            type="text"
                            class="ap-input"
                            placeholder="e.g. LEVEL, PRESSURE"
                            value={grantSpecialtiesCsv}
                            onInput={(e) => setGrantSpecialtiesCsv((e.target as HTMLInputElement).value)}
                          />
                        </label>
                        <label
                          style={{
                            gridColumn: "1 / -1",
                            display: "flex",
                            alignItems: "center",
                            gap: "6px",
                            fontSize: "12px",
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={grantSeniorReviewer}
                            onChange={(e) => setGrantSeniorReviewer((e.target as HTMLInputElement).checked)}
                          />
                          <span>Designate as Senior Reviewer for complex enquiries</span>
                        </label>
                      </div>
                    )}
                  </div>
                )}

                <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px" }}>
                  <span style={{ fontWeight: 600, color: "#424245" }}>Audit Note</span>
                  <input
                    type="text"
                    class="ap-input"
                    placeholder="Optional onboarding note…"
                    value={grantJustification}
                    onInput={(e) => setGrantJustification((e.target as HTMLInputElement).value)}
                    style={{ background: "#FFFFFF" }}
                  />
                </label>

                <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px", marginTop: "4px" }}>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost"
                    onClick={() => setAddMemberOpen(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    data-testid="submit-grant-user-role-btn"
                    class="ap-btn ap-btn-primary"
                    disabled={
                      busy ||
                      selectedCandidate.entra_oid === currentPrincipalOid ||
                      selectedRoleAlreadyActive ||
                      (selectedIsGuest && !guestConfirmed)
                    }
                    onClick={() => {
                      const wip = Math.min(50, Math.max(1, Math.trunc(Number(grantMaxWip) || 8)));
                      const specs = grantSpecialtiesCsv
                        .split(",")
                        .map((s) => s.trim())
                        .filter(Boolean);
                      void onGrantUserRole({
                        target_entra_oid: selectedCandidate.entra_oid,
                        // Empty for a person picked from the team lists; the server then
                        // requires that this tenant already has a record of them.
                        target_entra_tid: selectedCandidate.entra_tid || null,
                        target_display_name: cleanDisplayName(selectedCandidate.display_name),
                        target_upn: selectedCandidate.upn,
                        role_code: selectedRole,
                        confirm_external_guest: selectedIsGuest ? guestConfirmed : false,
                        justification:
                          grantJustification.trim() ||
                          `Granted ${humanizeRole(selectedRole)} access via Control Plane.`,
                        enroll_in_routing_roster:
                          selectedRole === "QUOTATION_ENGINEER" && enrollInRouting,
                        is_senior_reviewer: grantSeniorReviewer,
                        max_wip_cap: wip,
                        specialty_families: specs,
                      }).then((ok) => {
                        if (ok) {
                          setAddMemberOpen(false);
                        }
                      });
                    }}
                  >
                    {selectedRoleAlreadyActive ? "Role Already Active" : "Grant Access"}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Slide-Over Sheet 2: Queue Limits (`0` raw scheduler enum names or OID boxes) */}
      {queueLimitsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Enquiry Queue Limits"
          class="ap-sheet-backdrop"
          data-testid="queue-limits-sheet"
          onClick={() => setQueueLimitsOpen(false)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "flex", flexDirection: "column", gap: "14px" }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>Enquiry Queue Limits</h2>
              <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                Control active workload caps and reserved fast-lane capacity across your engineering team.
              </p>
            </div>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Max Active Cases per Engineer</span>
              <input
                type="number"
                min={1}
                max={50}
                class="ap-input ap-tabular"
                value={limitMaxActive}
                onInput={(e) => setLimitMaxActive((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Early Workload Warning Threshold</span>
              <input
                type="number"
                min={1}
                max={50}
                class="ap-input ap-tabular"
                value={limitSoftWarn}
                onInput={(e) => setLimitSoftWarn((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Reserved Fast-Lane Slots</span>
              <input
                type="number"
                min={0}
                max={10}
                class="ap-input ap-tabular"
                value={limitFastSlots}
                onInput={(e) => setLimitFastSlots((e.target as HTMLInputElement).value)}
              />
            </label>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px", paddingTop: "4px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setQueueLimitsOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-primary"
                disabled={busy}
                onClick={() => {
                  const maxActive = Math.min(50, Math.max(1, Math.trunc(Number(limitMaxActive) || 8)));
                  const softWarn = Math.min(maxActive, Math.max(1, Math.trunc(Number(limitSoftWarn) || 6)));
                  // 0 is a valid setting; fall back to 1 only when the field is empty or not a number.
                  const fastSlotsRaw = String(limitFastSlots).trim();
                  const fastSlotsParsed = fastSlotsRaw === "" ? Number.NaN : Number(fastSlotsRaw);
                  const fastSlots = Number.isFinite(fastSlotsParsed)
                    ? Math.min(10, Math.max(0, Math.trunc(fastSlotsParsed)))
                    : 1;
                  onSaveQueueLimits({
                    max_active_cases_per_engineer: maxActive,
                    soft_wip_warn_threshold: softWarn,
                    fast_lane_reserved_slots: fastSlots,
                  });
                  setQueueLimitsOpen(false);
                }}
              >
                Save Queue Limits
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Slide-Over Sheet 3: Edit Engineer Routing Settings */}
      {editingEngineer && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Edit Routing Settings"
          class="ap-sheet-backdrop"
          onClick={() => setEditingEngineer(null)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "flex", flexDirection: "column", gap: "14px" }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>
                Routing Settings · {editingEngineer.engineer_display_name}
              </h2>
              <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                Adjust maximum active RFQs and product family specialties.
              </p>
            </div>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Max Active Cases (1–50)</span>
              <input
                type="number"
                min={1}
                max={50}
                class="ap-input ap-tabular"
                value={editWipCap}
                onInput={(e) => setEditWipCap((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Instrument Specialties (comma-separated)</span>
              <input
                type="text"
                class="ap-input"
                value={editSpecialties}
                onInput={(e) => setEditSpecialties((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "12.5px" }}>
              <input
                type="checkbox"
                checked={editSenior}
                onChange={(e) => setEditSenior((e.target as HTMLInputElement).checked)}
              />
              <span>Senior Reviewer for escalated enquiries</span>
            </label>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setEditingEngineer(null)}>
                Cancel
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-primary"
                disabled={busy}
                onClick={() => {
                  const wip = Math.min(50, Math.max(1, Math.trunc(Number(editWipCap) || 8)));
                  const specs = editSpecialties
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean);
                  onUpdateRoutingMember(editingEngineer.engineer_entra_oid, {
                    engineer_display_name: editingEngineer.engineer_display_name,
                    is_senior_reviewer: editSenior,
                    is_available: editingEngineer.is_available,
                    max_wip_cap: wip,
                    specialties: specs,
                  });
                  setEditingEngineer(null);
                }}
              >
                Save Settings
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Slide-Over Sheet 4: Revoke / Suspend User Access Modal (`FR-01`) */}
      {revokeTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Revoke User Access"
          class="ap-sheet-backdrop"
          data-testid="revoke-user-access-modal"
          onClick={() => setRevokeTarget(null)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "flex", flexDirection: "column", gap: "14px" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <LockIcon size={16} />
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600, color: "#D70015" }}>
                Revoke Access · {revokeTarget.displayName}
              </h2>
            </div>
            <p style={{ margin: 0, fontSize: "12.5px", color: "#424245", lineHeight: 1.5 }}>
              Removes selected role bindings (
              {effectiveRevokeRoles.length > 0
                ? effectiveRevokeRoles.map(humanizeRole).join(", ")
                : "none selected"}
              ), suspends sessions immediately when selected, marks Quotation Engineers unavailable in RFQ routing, and
              writes a signed cryptographic audit receipt.
            </p>

            {revokeTarget.roles.length > 1 && (
              <div
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#F5F5F7",
                  display: "flex",
                  flexDirection: "column",
                  gap: "6px",
                  fontSize: "12px",
                }}
              >
                <div style={{ fontWeight: 600, color: "#424245" }}>Roles to Revoke</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "10px" }}>
                  {revokeTarget.roles.map((rc) => {
                    const checked = selectedRevokeRoles.includes(rc);
                    return (
                      <label
                        key={rc}
                        style={{ display: "inline-flex", alignItems: "center", gap: "5px", cursor: "pointer" }}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            const nextChecked = (e.target as HTMLInputElement).checked;
                            const nextRoles = nextChecked
                              ? Array.from(new Set([...selectedRevokeRoles, rc]))
                              : selectedRevokeRoles.filter((x) => x !== rc);
                            setSelectedRevokeRoles(nextRoles);
                            if (nextRoles.length < revokeTarget.roles.length) {
                              setSuspendAllRevoke(false);
                            } else {
                              setSuspendAllRevoke(true);
                            }
                          }}
                        />
                        <span>{humanizeRole(rc)}</span>
                      </label>
                    );
                  })}
                </div>
                <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", marginTop: "2px", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={suspendAllRevoke}
                    onChange={(e) => setSuspendAllRevoke((e.target as HTMLInputElement).checked)}
                  />
                  <span>Suspend all active sessions (requires re-grant before any access resumes)</span>
                </label>
              </div>
            )}

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12.5px" }}>
              <span>Offboarding or Revocation Reason</span>
              <input
                type="text"
                class="ap-input"
                placeholder="Required audit reason (min 3 characters)…"
                value={revokeReason}
                onInput={(e) => setRevokeReason((e.target as HTMLInputElement).value)}
              />
            </label>

            {requiresContinuityOverride && (
              <label
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#FEF3C7",
                  border: "1px solid #F59E0B",
                  color: "#92400E",
                  display: "flex",
                  flexDirection: "column",
                  gap: "6px",
                  fontSize: "12px",
                }}
              >
                <span>
                  <strong>2-Key Continuity Warning:</strong> Revoking this user drops active Catalog Stewards or
                  Safety Approvers below 2. Enter an explicit continuity confirmation reason to proceed:
                </span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Continuity override reason…"
                  value={continuityOverride}
                  onInput={(e) => setContinuityOverride((e.target as HTMLInputElement).value)}
                  style={{ background: "#FFFFFF" }}
                />
              </label>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setRevokeTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                data-testid="confirm-revoke-user-btn"
                class="ap-btn ap-btn-danger-ghost"
                disabled={
                  busy ||
                  (effectiveRevokeRoles.length === 0 && !suspendAllRevoke) ||
                  revokeReason.trim().length < 3 ||
                  (requiresContinuityOverride && continuityOverride.trim().length < 3)
                }
                onClick={() => {
                  const fullSuspend = suspendAllRevoke;
                  onRevokeUserAccess({
                    targetOid: revokeTarget.oid,
                    roleCodes: effectiveRevokeRoles,
                    suspendAllAccess: fullSuspend,
                    reason: revokeReason.trim(),
                    continuityOverrideReason: requiresContinuityOverride
                      ? continuityOverride.trim()
                      : null,
                  });
                  setRevokeTarget(null);
                }}
              >
                {suspendAllRevoke
                  ? "Revoke & Suspend Immediately"
                  : "Revoke Selected Roles"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Slide-Over Sheet 5: + Connect Watched Folder */}
      {connectFolderOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Connect Watched Folder"
          class="ap-sheet-backdrop"
          data-testid="connect-watched-folder-sheet"
          onClick={() => setConnectFolderOpen(false)}
        >
          <div
            class="ap-confirm-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ width: "min(520px, 95vw)", display: "flex", flexDirection: "column", gap: "12px" }}
          >
            <div>
              <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600 }}>Connect Watched Folder</h2>
              <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
                Bind a certificate-authenticated Windows folder sync connection.
              </p>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Connection Label</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="e.g. Sales Enquiries Share"
                  value={folderName}
                  onInput={(e) => setFolderName((e.target as HTMLInputElement).value)}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Folder Purpose</span>
                <select
                  class="ap-select"
                  value={folderMode}
                  onChange={(e) =>
                    setFolderMode((e.target as HTMLSelectElement).value as "DEMAND_INTAKE" | "SUPPLY_SYNC")
                  }
                >
                  <option value="DEMAND_INTAKE">Customer Enquiries</option>
                  <option value="SUPPLY_SYNC">Product Catalogs</option>
                </select>
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Folder Path Label</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="e.g. D:\IncomingRFQs"
                  value={folderPathLabel}
                  onInput={(e) => setFolderPathLabel((e.target as HTMLInputElement).value)}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Hourly File Limit</span>
                <input
                  type="number"
                  min={1}
                  class="ap-input ap-tabular"
                  value={folderRateLimit}
                  onInput={(e) => setFolderRateLimit((e.target as HTMLInputElement).value)}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Entra App Client ID</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Application ID"
                  value={folderClientId}
                  onInput={(e) => setFolderClientId((e.target as HTMLInputElement).value)}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "12px" }}>
                <span>Service Principal ID</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Object ID"
                  value={folderSpOid}
                  onInput={(e) => setFolderSpOid((e.target as HTMLInputElement).value)}
                />
              </label>

              <label
                style={{
                  gridColumn: "1 / -1",
                  display: "flex",
                  flexDirection: "column",
                  gap: "3px",
                  fontSize: "12px",
                }}
              >
                <span>Certificate SHA-256 Thumbprint</span>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="64-character certificate digest"
                  value={folderCertSha}
                  onInput={(e) => setFolderCertSha((e.target as HTMLInputElement).value)}
                />
              </label>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px", paddingTop: "6px" }}>
              <button type="button" class="ap-btn ap-btn-ghost" onClick={() => setConnectFolderOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-primary"
                disabled={
                  busy ||
                  !folderName.trim() ||
                  !folderClientId.trim() ||
                  !folderSpOid.trim() ||
                  folderCertSha.trim().length !== 64
                }
                onClick={() => {
                  onConnectWatchedFolder({
                    daemon_name: folderName.trim(),
                    sync_mode: folderMode,
                    entra_app_client_id: folderClientId.trim(),
                    entra_service_principal_oid: folderSpOid.trim(),
                    cert_thumbprint_sha256: folderCertSha.trim().toLowerCase(),
                    watched_root_label: folderPathLabel.trim() || "Watched Folder",
                    max_files_per_hour: Math.max(1, Math.trunc(Number(folderRateLimit) || 500)),
                  });
                  setConnectFolderOpen(false);
                }}
              >
                Connect Folder
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

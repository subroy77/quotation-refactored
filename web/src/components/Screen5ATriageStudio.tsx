/**
 * `Screen 5A` Review & Publish Studio (`Screen5ATriageStudio.tsx` — μ M1-UI Part 2C Apple HIG Overhaul).
 *
 * - Single clean header + 1 unified Publish Banner (zero repeated telemetry rows or duplicate Spot-Check button)
 * - Apple Confirmation Sheet on `Publish Catalog` (summary + optional Steward note + Ed25519 seal)
 * - Single collapsible `Audit Proof ›` disclosure drawer (Policy mode, ETag, Ed25519 receipts, 5-species Outbox)
 * - Single Apple Segmented Control + inline search (`Overlaps` · `Splits & Edits` · `Ready` — zero redundant jump-pill strip)
 * - Calm white Overlap Decision Cards (`3px` amber left accent, plain 1-line recommendation, visual Detail Score bars,
 *   4-way segmented selector, preserving inline Cross-Cluster Guard)
 * - 1 shared plain-English `<SliceRowEditor />` eliminating both copy-pasted 7-column raw SQL enum tables
 * - Apple Settings-style grouped white Ready list (`Pending Publish` / `Published` pills, clean 3-column rows)
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import { hasActiveWorkbenchAuth } from "../auth/pkceOidcClient";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import {
  ApiHttpError,
  fetchCohortBarrierStatus,
  fetchReadyTriagePage,
  fetchSupplyOutboxSummary,
  fetchSupplyTriageQueue,
  notifySupplyBatchActivityStarted,
  postAskOrReproposeStewardTriage,
  postExcludeCorruptJob,
  postRatifyTenantCohort,
  postResolveStewardTriage,
  postRunCorpusTriage,
  postTriggerTriageReanalysis,
  fetchTriageReanalysisDiff,
  postCommitTriageReanalysis,
} from "../api/client";
import { CatalogReTriageControlsPanel } from "./CatalogReTriageControlsPanel";
import {
  evaluateSupplyEpochOccConflict,
  SupplyOccRebaseBanner,
} from "../screens/Screen5SupplyStudio/panels/SupplyOccRebaseBanner";
import {
  AlertIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  CloseIcon,
  HelpIcon,
  LockIcon,
  RefreshIcon,
} from "./AppleIcons";
import { GlossarySup } from "./GlossaryTerm";
import { humanizeSliceRoleShort, SliceRowEditor } from "./SliceRowEditor";
import { TriageReasoningSuperscript } from "./TriageReasoningSuperscript";
import type {
  BatchTriageQueueSnapshotDto,
  CohortBarrierStatusSnapshotDto,
  CommittedSourceSliceDto,
  GenerativeSlotDensityScoreDto,
  OccRebaseConflictSnapshot,
  OutboxSummarySnapshotDto,
  OverlapResolutionModeCode,
  PersonaLensSelection,
  ProposedArtifactSliceDto,
  ReadyTriagePageSnapshotDto,
  SixDomainAuthorityVectorDto,
  SliceAuthorityRoleCode,
  SliceTopologyCode,
  TriageClusterConflictGroupViewDto,
  TriageQueueItemCardDto,
  TriageReanalysisDiffViewDto,
} from "../types/api";

interface Screen5ATriageStudioProps {
  personaLens: PersonaLensSelection;
  canRatifyTriagePin: boolean;
  busyArtifactId?: string | null;
  onOpenGlossary?: () => void;
  onInspectArtifactInStudio: (artifactId: string, originalFilename: string) => void;
}

const MODE_SEGMENTS: Array<{ code: OverlapResolutionModeCode; short: string; explain: string }> = [
  {
    code: "MODE_1_PRIMARY_AND_SUMMARY",
    short: "Primary + Summary",
    explain: "Keep highest-detail brochure as Primary Master and companions as Summary.",
  },
  {
    code: "MODE_2_VARIANT_PARTITION",
    short: "Variants",
    explain: "Keep all as Primary Masters under distinct sub-series partition keys (e.g. 81 / 91 / AQUA).",
  },
  {
    code: "MODE_3_SUPERSEDE_PRIOR",
    short: "Replace",
    explain: "New primary replaces older active revision (older slice marked superseded).",
  },
  {
    code: "MODE_4_SEPARATE_COUSIN_FAMILY",
    short: "Separate Family",
    explain: "Commit each as a standalone family code and record a cousin link hint.",
  },
];

function formatUnitsCompact(units: number[]): string {
  const first = units[0];
  if (first === undefined) {
    return "—";
  }
  const ranges: string[] = [];
  let start = first;
  let prev = first;
  for (let i = 1; i < units.length; i += 1) {
    const cur = units[i];
    if (cur === undefined) {
      continue;
    }
    if (cur === prev + 1) {
      prev = cur;
    } else {
      ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
      start = cur;
      prev = cur;
    }
  }
  ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
  return ranges.join(", ");
}

function parseUnitsExpression(expr: string, maxUnits: number): number[] {
  const out = new Set<number>();
  for (const rawPart of expr.split(",")) {
    const part = rawPart.trim();
    if (!part) {
      continue;
    }
    if (part.includes("-")) {
      const splitParts = part.split("-", 2);
      const aStr = splitParts[0];
      const bStr = splitParts[1];
      if (aStr !== undefined && bStr !== undefined) {
        const a = Number(aStr.trim());
        const b = Number(bStr.trim());
        if (Number.isInteger(a) && Number.isInteger(b) && a >= 1 && b >= a) {
          for (let u = a; u <= Math.min(b, maxUnits); u += 1) {
            out.add(u);
          }
        }
      }
    } else {
      const n = Number(part);
      if (Number.isInteger(n) && n >= 1 && n <= maxUnits) {
        out.add(n);
      }
    }
  }
  return Array.from(out).sort((x, y) => x - y);
}

function humanizeClampReason(code: string): string {
  const map: Record<string, string> = {
    C1_AUTHORITY_CONFLICT: "Two brochures claim the same product family",
    MULTI_FAMILY_OR_MULTI_SLICE_SPLIT: "Multiple families / page splits inside one PDF",
    NON_FULL_ARTIFACT_TOPOLOGY_REQUIRES_STEWARD_PIN: "Partial or sparse page slice needs Steward sign-off",
    LEXICAL_TYPO_CORRECTION: "Filename spelling differs from printed model code",
    OPTICAL_CONFIDENCE_BELOW_9500_BPS: "Optical confidence below 95% auto-stage bar",
    OPTICAL_SCAN_UNREADABLE: "Scan quality unreadable (0% optical confidence)",
    CONCURRENT_FAMILY_EPOCH_RACE: "Concurrent family revision race detected",
    DEPTH_LAW_D1_C4_COMPENDIUM_CLAMPED: "Overview brochure locked out of rules/physics (Depth Law D1)",
  };
  return map[code] ?? code;
}

function humanizeEvidenceBand(band: string): string {
  const map: Record<string, string> = {
    EXACT_TITLE_AND_CODE_MATCH: "Exact Title & Code Match",
    STRONG_STRUCTURAL_MATCH: "Strong Structural Match",
    INFERRED_OR_FUZZY_MATCH: "Unseen / Inferred Family Match",
    AMBIGUOUS_OR_CONFLICT: "Ambiguous / Needs Review",
  };
  return map[band] ?? (band || "Manual Review");
}

function defaultAuthorityVectorForRole(role: SliceAuthorityRoleCode): SixDomainAuthorityVectorDto {
  switch (role) {
    case "C1_GENERATIVE_MASTER":
      return {
        t_grammar: "GOVERN",
        t_physics: "GOVERN",
        t_statutory: "CITE_ONLY",
        t_accessories: "ENRICH",
        t_marketing: "GOVERN",
        t_enclosure: "GOVERN",
      };
    case "C1_SUMMARY_COMPANION":
      return {
        t_grammar: "CITE_ONLY",
        t_physics: "CITE_ONLY",
        t_statutory: "CITE_ONLY",
        t_accessories: "ENRICH",
        t_marketing: "ENRICH",
        t_enclosure: "ENRICH",
      };
    case "C2_EXTENSION_SUPPLEMENT":
      return {
        t_grammar: "ENRICH",
        t_physics: "ENRICH",
        t_statutory: "CITE_ONLY",
        t_accessories: "GOVERN",
        t_marketing: "ENRICH",
        t_enclosure: "ENRICH",
      };
    case "C3_PARTNER_OEM_MASTER":
      return {
        t_grammar: "GOVERN",
        t_physics: "GOVERN",
        t_statutory: "CITE_ONLY",
        t_accessories: "ENRICH",
        t_marketing: "GOVERN",
        t_enclosure: "GOVERN",
      };
    case "C4_MARKET_COMPENDIUM":
      return {
        t_grammar: "NONE",
        t_physics: "NONE",
        t_statutory: "NONE",
        t_accessories: "CITE_ONLY",
        t_marketing: "ENRICH",
        t_enclosure: "ENRICH",
      };
    case "S1_2_IOM_MANUAL":
      return {
        t_grammar: "NONE",
        t_physics: "ENRICH",
        t_statutory: "CITE_ONLY",
        t_accessories: "ENRICH",
        t_marketing: "NONE",
        t_enclosure: "ENRICH",
      };
    case "S1_6_STATUTORY_CERT":
      return {
        t_grammar: "NONE",
        t_physics: "ENRICH",
        t_statutory: "GOVERN",
        t_accessories: "NONE",
        t_marketing: "NONE",
        t_enclosure: "GOVERN",
      };
  }
}

function inferSliceTopologyForUnits(
  units: number[],
  totalUnits: number,
  currentTopology: SliceTopologyCode
): SliceTopologyCode {
  if (currentTopology === "CO_PRINTED_SHARED_PAGES") {
    return "CO_PRINTED_SHARED_PAGES";
  }
  const first = units[0];
  const last = units[units.length - 1];
  if (first === undefined || last === undefined) {
    return currentTopology;
  }
  if (units.length === totalUnits && first === 1 && last === totalUnits) {
    return "FULL_ARTIFACT";
  }
  let contiguous = true;
  for (let i = 1; i < units.length; i += 1) {
    const prev = units[i - 1];
    const cur = units[i];
    if (prev !== undefined && cur !== undefined && cur !== prev + 1) {
      contiguous = false;
      break;
    }
  }
  return contiguous ? "CONTIGUOUS_RANGE" : "SPARSE_PAGE_SET";
}

function createBlankDraftSlice(totalUnits: number): ProposedArtifactSliceDto {
  const safeMax = Math.max(1, totalUnits);
  const role: SliceAuthorityRoleCode = "C1_GENERATIVE_MASTER";
  return {
    target_family_code: "",
    variant_partition_key: "ROOT",
    slice_role: role,
    slice_topology: safeMax === 1 ? "FULL_ARTIFACT" : "CONTIGUOUS_RANGE",
    unit_indices: [1],
    unit_start: 1,
    unit_end: 1,
    family_selector_hint: null,
    market_scope_tags: ["GLOBAL_ALL"],
    authority_vector: defaultAuthorityVectorForRole(role),
    density_score: {
      has_ordering_box: false,
      slot_count: 0,
      total_option_token_chars: 0,
      cad_formula_count: 0,
      spec_table_count: 0,
      score_points: 0,
    },
    cited_block_lexoranks: [],
    supersedes_artifact_id: null,
    rationale_summary: "Steward-added virtual page-set slice.",
    suggested_variant_partition_key: null,
    cousin_taxonomy_edge_hint: null,
  };
}

function committedSliceToDraft(sl: CommittedSourceSliceDto): ProposedArtifactSliceDto {
  const mat = sl.authority_matrix_json;
  const defaults = defaultAuthorityVectorForRole(sl.slice_role);
  const authVec: SixDomainAuthorityVectorDto = {
    t_grammar: typeof mat.t_grammar === "string" ? mat.t_grammar : defaults.t_grammar,
    t_physics: typeof mat.t_physics === "string" ? mat.t_physics : defaults.t_physics,
    t_statutory: typeof mat.t_statutory === "string" ? mat.t_statutory : defaults.t_statutory,
    t_accessories: typeof mat.t_accessories === "string" ? mat.t_accessories : defaults.t_accessories,
    t_marketing: typeof mat.t_marketing === "string" ? mat.t_marketing : defaults.t_marketing,
    t_enclosure: typeof mat.t_enclosure === "string" ? mat.t_enclosure : defaults.t_enclosure,
  };
  const rawDs = mat.density_score as Partial<GenerativeSlotDensityScoreDto> | undefined;
  const densityScore: GenerativeSlotDensityScoreDto = {
    has_ordering_box: Boolean(rawDs?.has_ordering_box),
    slot_count: Number(rawDs?.slot_count ?? 0),
    total_option_token_chars: Number(rawDs?.total_option_token_chars ?? 0),
    cad_formula_count: Number(rawDs?.cad_formula_count ?? 0),
    spec_table_count: Number(rawDs?.spec_table_count ?? 0),
    score_points: Number(rawDs?.score_points ?? 0),
  };
  const rawRanks = Array.isArray(mat.cited_block_lexoranks)
    ? mat.cited_block_lexoranks.map((r) => String(r))
    : [];
  const rawCousin =
    mat.cousin_taxonomy_edge_hint &&
    typeof mat.cousin_taxonomy_edge_hint === "object" &&
    !Array.isArray(mat.cousin_taxonomy_edge_hint)
      ? (mat.cousin_taxonomy_edge_hint as Record<string, string>)
      : null;
  return {
    target_family_code: sl.target_family_code,
    variant_partition_key: sl.variant_partition_key || "ROOT",
    slice_role: sl.slice_role,
    slice_topology: sl.slice_topology,
    unit_indices: [...sl.unit_indices],
    unit_start: sl.unit_start,
    unit_end: sl.unit_end,
    family_selector_hint: sl.family_selector_hint,
    market_scope_tags: sl.market_scope_tags.length > 0 ? [...sl.market_scope_tags] : ["GLOBAL_ALL"],
    authority_vector: authVec,
    density_score: densityScore,
    cited_block_lexoranks: rawRanks,
    supersedes_artifact_id: typeof mat.supersedes_artifact_id === "string" ? mat.supersedes_artifact_id : null,
    rationale_summary: "Steward pre-#07 edit of committed slice.",
    suggested_variant_partition_key:
      typeof mat.suggested_variant_partition_key === "string" ? mat.suggested_variant_partition_key : null,
    cousin_taxonomy_edge_hint: rawCousin,
  };
}

interface DemotedSiblingClusterNotice {
  otherClusterKey: string;
  winnerFilename: string;
}

/**
 * A6 Cross-Cluster Guard: when a multi-slice candidate (e.g. a compendium brochure) also appears
 * in another open overlap cluster where a dedicated brochure ranks #1 above it, demote that
 * embedded sibling C1 slice to C1_SUMMARY_COMPANION on commit so resolving THIS cluster first
 * never steals C1 Master ownership from the dedicated brochure in the sibling cluster.
 */
function findDemotedSiblingC1Clusters(
  cand: TriageQueueItemCardDto,
  currentClusterKey: string,
  allClusters: TriageClusterConflictGroupViewDto[]
): Map<string, DemotedSiblingClusterNotice> {
  const demoted = new Map<string, DemotedSiblingClusterNotice>();
  for (const otherCl of allClusters) {
    if (otherCl.cluster_key === currentClusterKey) {
      continue;
    }
    const topWinner = otherCl.candidates[0];
    if (topWinner === undefined || topWinner.job_id === cand.job_id) {
      continue;
    }
    if (otherCl.candidates.some((c) => c.job_id === cand.job_id)) {
      demoted.set(otherCl.target_family_code.toUpperCase(), {
        otherClusterKey: otherCl.cluster_key,
        winnerFilename: topWinner.original_filename,
      });
    }
  }
  return demoted;
}

type TriageDeckTab = "overlaps" | "singles" | "green";
type ReadyStatusFilter = "all" | "staged" | "sealed";
type ReadyGroupMode = "family" | "flat";
const SINGLES_PAGE_SIZE = 10;
const READY_PAGE_SIZE = 50;
const OUTBOX_PAGE_SIZE = 25;

function humanizeOutboxSpecies(species: string): string {
  const map: Record<string, string> = {
    SLICE_REGISTERED: "Brochure Slice",
    TEMPLATE_ASSET_STAGED: "Offer Template",
    STATUTORY_CERT_CHANGED: "Safety Certificate",
    NORMATIVE_PACK_RATIFIED: "Engineering Standard",
    STEWARD_POLICY_OR_OVERLAY_PINNED: "Steward Policy",
  };
  return map[species] ?? species;
}

function humanizeDeltaKind(delta: string): string {
  const map: Record<string, string> = {
    INITIAL_SLICE_COMMIT: "Initial Publish",
    UNIT_CONTENT_DELTA: "Updated Pages",
    EXTRACTION_GEN_UPGRADE: "OCR Re-Run",
    STEWARD_TRIAGE_REPIN: "Slice Re-Pinned",
  };
  return map[delta] ?? delta;
}

function pickSliceForClusterFamily(
  cand: TriageQueueItemCardDto,
  clusterFamilyCode: string
): ProposedArtifactSliceDto | undefined {
  const slices = cand.proposal?.proposed_slices;
  if (!slices || slices.length === 0) {
    return undefined;
  }
  const targetUpper = clusterFamilyCode.toUpperCase();
  return slices.find((s) => s.target_family_code.toUpperCase() === targetUpper) ?? slices[0];
}

function summarizeRecommendation(cluster: TriageClusterConflictGroupViewDto): string {
  const top = cluster.candidates[0];
  const rest = cluster.candidates.slice(1);
  if (!top) {
    return `Resolve overlap for family ${cluster.target_family_code}`;
  }
  if (cluster.recommended_mode === "MODE_1_PRIMARY_AND_SUMMARY" && rest.length > 0) {
    return `Recommended: Keep ${top.original_filename} (${top.total_units}p) as Primary, ${rest
      .map((r) => `${r.original_filename} (${r.total_units}p)`)
      .join(" & ")} as Summary`;
  }
  if (cluster.recommended_mode === "MODE_2_VARIANT_PARTITION") {
    return `Recommended: Keep as distinct ${cluster.target_family_code} Variants`;
  }
  if (cluster.recommended_mode === "MODE_3_SUPERSEDE_PRIOR") {
    return `Recommended: Replace prior ${cluster.target_family_code} brochure with ${top.original_filename}`;
  }
  return `Recommended: Separate into distinct cousin families (${cluster.target_family_code})`;
}

export function Screen5ATriageStudio(props: Screen5ATriageStudioProps) {
  const { personaLens, canRatifyTriagePin, busyArtifactId, onOpenGlossary, onInspectArtifactInStudio } = props;

  const [queue, setQueue] = useState<BatchTriageQueueSnapshotDto | null>(null);
  const [readyPageSnap, setReadyPageSnap] = useState<ReadyTriagePageSnapshotDto | null>(null);
  const [readyLoading, setReadyLoading] = useState<boolean>(false);
  const [readyGroupMode, setReadyGroupMode] = useState<ReadyGroupMode>("flat");
  const [readyAutoGroupInit, setReadyAutoGroupInit] = useState<boolean>(false);
  const [collapsedFamilies, setCollapsedFamilies] = useState<Record<string, boolean>>({});
  const [barrierStatus, setBarrierStatus] = useState<CohortBarrierStatusSnapshotDto | null>(null);
  const [outboxSummary, setOutboxSummary] = useState<OutboxSummarySnapshotDto | null>(null);
  const [outboxOffset, setOutboxOffset] = useState<number>(0);
  const [outboxLoading, setOutboxLoading] = useState<boolean>(false);
  const [sealingCohort, setSealingCohort] = useState<boolean>(false);
  const [showPublishSheet, setShowPublishSheet] = useState<boolean>(false);
  const [showAuditProof, setShowAuditProof] = useState<boolean>(false);
  const [stewardSealNote, setStewardSealNote] = useState<string>("");
  const [excludeReasonByJob, setExcludeReasonByJob] = useState<Record<string, string>>({});
  const [excludingJobId, setExcludingJobId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [runningW5, setRunningW5] = useState<boolean>(false);
  const [resolvingKey, setResolvingKey] = useState<string | null>(null);
  const [statusToast, setStatusToast] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [occConflict, setOccConflict] = useState<OccRebaseConflictSnapshot | null>(null);
  const [reTriageRunId, setReTriageRunId] = useState<string | null>(null);
  const [reTriageDiff, setReTriageDiff] = useState<TriageReanalysisDiffViewDto | null>(null);
  const [reTriageBusy, setReTriageBusy] = useState<boolean>(false);
  const [reTriageCommitBusy, setReTriageCommitBusy] = useState<boolean>(false);
  const [activeDeckTab, setActiveDeckTab] = useState<TriageDeckTab>("green");
  const [readyFilter, setReadyFilter] = useState<ReadyStatusFilter>("all");
  const [readyFilterInit, setReadyFilterInit] = useState<boolean>(false);
  const [singlePage, setSinglePage] = useState<number>(1);
  const [readyOffset, setReadyOffset] = useState<number>(0);
  const [deckSearch, setDeckSearch] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");

  const [selectedModeByCluster, setSelectedModeByCluster] = useState<Record<string, OverlapResolutionModeCode>>({});
  const [primaryJobByCluster, setPrimaryJobByCluster] = useState<Record<string, string>>({});
  const [partitionByJob, setPartitionByJob] = useState<Record<string, string>>({});
  const [cousinFamilyByJob, setCousinFamilyByJob] = useState<Record<string, string>>({});
  const [singleSlicesDraft, setSingleSlicesDraft] = useState<Record<string, ProposedArtifactSliceDto[]>>({});
  const [overlapSlicesDraftByJob, setOverlapSlicesDraftByJob] = useState<Record<string, ProposedArtifactSliceDto[]>>({});
  const [expandedOverlapEditorJobId, setExpandedOverlapEditorJobId] = useState<string | null>(null);
  const [askDraftByJob, setAskDraftByJob] = useState<Record<string, string>>({});
  const [askBusyJobId, setAskBusyJobId] = useState<string | null>(null);
  const [askRevisionByJob, setAskRevisionByJob] = useState<Record<string, number>>({});
  const [askResultByJob, setAskResultByJob] = useState<
    Record<string, { answer_summary: string; triage_tier: string; w3c_trace_id: string }>
  >({});
  const [askErrorByJob, setAskErrorByJob] = useState<Record<string, string>>({});
  const [editingGreenJobId, setEditingGreenJobId] = useState<string | null>(null);
  const [greenSlicesDraft, setGreenSlicesDraft] = useState<Record<string, ProposedArtifactSliceDto[]>>({});

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedSearch(deckSearch.trim());
      setSinglePage(1);
      setReadyOffset(0);
    }, 180);
    return () => window.clearTimeout(t);
  }, [deckSearch]);

  useEffect(() => {
    if (!statusToast) {
      return;
    }
    const t = window.setTimeout(() => setStatusToast(null), 6_000);
    return () => window.clearTimeout(t);
  }, [statusToast]);

  useEffect(() => {
    function onEsc(ev: KeyboardEvent): void {
      if (ev.key === "Escape") {
        setShowPublishSheet(false);
      }
    }
    document.addEventListener("keydown", onEsc);
    return () => document.removeEventListener("keydown", onEsc);
  }, []);

  function seedInteractiveState(snap: BatchTriageQueueSnapshotDto, preserveTab = false): void {
    const nextModes: Record<string, OverlapResolutionModeCode> = {};
    const nextPrimary: Record<string, string> = {};
    const nextPart: Record<string, string> = {};
    const nextCousin: Record<string, string> = {};
    for (const cl of snap.amber_overlap_clusters) {
      nextModes[cl.cluster_key] = cl.recommended_mode;
      const topCand = cl.candidates[0];
      if (topCand !== undefined) {
        nextPrimary[cl.cluster_key] = topCand.job_id;
      }
      for (const cand of cl.candidates) {
        const matchedSl = pickSliceForClusterFamily(cand, cl.target_family_code);
        nextPart[cand.job_id] =
          matchedSl?.suggested_variant_partition_key ||
          cand.original_filename.replace(/\.pdf$/i, "").replace(/[^A-Za-z0-9]+/g, "_").toUpperCase();
        nextCousin[cand.job_id] = matchedSl?.target_family_code || cl.target_family_code;
      }
    }
    const nextSingles: Record<string, ProposedArtifactSliceDto[]> = {};
    for (const card of snap.amber_single_cards) {
      nextSingles[card.job_id] = (card.proposal?.proposed_slices ?? []).map((s) => ({
        ...s,
        unit_indices: [...s.unit_indices],
      }));
    }
    // A refresh after approving one card must not reset the others. A card that is still in
    // the queue keeps the steward's choice; only new cards get the suggested default, and
    // cards that left the queue are dropped.
    const keepLocal = <T,>(prev: Record<string, T>, seeded: Record<string, T>): Record<string, T> => {
      const merged: Record<string, T> = {};
      for (const key of Object.keys(seeded)) {
        merged[key] = Object.prototype.hasOwnProperty.call(prev, key) ? prev[key]! : seeded[key]!;
      }
      return merged;
    };
    setSelectedModeByCluster((prev) => keepLocal(prev, nextModes));
    setPrimaryJobByCluster((prev) => {
      const merged = keepLocal(prev, nextPrimary);
      // A chosen primary file must still be one of the cluster's files.
      for (const cl of snap.amber_overlap_clusters) {
        const chosen = merged[cl.cluster_key];
        if (chosen !== undefined && !cl.candidates.some((c) => c.job_id === chosen)) {
          const seeded = nextPrimary[cl.cluster_key];
          if (seeded !== undefined) {
            merged[cl.cluster_key] = seeded;
          } else {
            delete merged[cl.cluster_key];
          }
        }
      }
      return merged;
    });
    setPartitionByJob((prev) => keepLocal(prev, nextPart));
    setCousinFamilyByJob((prev) => keepLocal(prev, nextCousin));
    setSingleSlicesDraft((prev) => keepLocal(prev, nextSingles));
    if (!preserveTab) {
      setSinglePage(1);
      setReadyOffset(0);
      if (snap.amber_overlap_clusters.length > 0) {
        setActiveDeckTab("overlaps");
      } else if (snap.amber_single_cards.length > 0) {
        setActiveDeckTab("singles");
      } else {
        setActiveDeckTab("green");
      }
    }
  }

  async function refreshReadyPage(opts?: {
    offset?: number;
    q?: string;
    status?: ReadyStatusFilter;
    groupBy?: ReadyGroupMode;
  }): Promise<void> {
    if (!hasActiveWorkbenchAuth()) {
      return;
    }
    setReadyLoading(true);
    try {
      const snap = await fetchReadyTriagePage(personaLens, {
        limit: READY_PAGE_SIZE,
        offset: opts?.offset ?? readyOffset,
        q: opts?.q ?? debouncedSearch,
        status: opts?.status ?? readyFilter,
        groupBy: opts?.groupBy ?? readyGroupMode,
      });
      setReadyPageSnap(snap);
      if (!readyAutoGroupInit && snap.total_count > 50) {
        setReadyAutoGroupInit(true);
        setReadyGroupMode("family");
      }
      if (!readyFilterInit) {
        setReadyFilterInit(true);
        if (snap.staged_count > 0 && snap.sealed_count > 0) {
          setReadyFilter("staged");
        }
      }
    } catch (readyErr: unknown) {
      reportUiDiagnosticError("refreshReadyPage", readyErr, { quietConsoleOnly: true });
    } finally {
      setReadyLoading(false);
    }
  }

  async function refreshOutboxPage(offsetVal: number = outboxOffset): Promise<void> {
    if (!hasActiveWorkbenchAuth()) {
      return;
    }
    setOutboxLoading(true);
    try {
      const ob = await fetchSupplyOutboxSummary(personaLens, {
        limit: OUTBOX_PAGE_SIZE,
        offset: offsetVal,
      });
      setOutboxSummary(ob);
    } catch (outboxErr: unknown) {
      reportUiDiagnosticError("refreshOutboxPage", outboxErr, { quietConsoleOnly: true });
    } finally {
      setOutboxLoading(false);
    }
  }

  async function refreshQueue(preserveTab = false): Promise<void> {
    if (!hasActiveWorkbenchAuth()) {
      return;
    }
    setLoading(true);
    try {
      const [snap, barrier, obSummary] = await Promise.all([
        fetchSupplyTriageQueue(personaLens, null, { includeGreen: false }),
        fetchCohortBarrierStatus(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("fetchCohortBarrierStatus", err, { quietConsoleOnly: true });
          return null;
        }),
        fetchSupplyOutboxSummary(personaLens, { limit: OUTBOX_PAGE_SIZE, offset: outboxOffset }).catch(
          (err: unknown) => {
            reportUiDiagnosticError("fetchSupplyOutboxSummary", err, { quietConsoleOnly: true });
            return null;
          }
        ),
      ]);
      setQueue(snap);
      if (barrier !== null) {
        setBarrierStatus(barrier);
      }
      if (obSummary !== null) {
        setOutboxSummary(obSummary);
      }
      seedInteractiveState(snap, preserveTab);
      await refreshReadyPage({
        offset: preserveTab ? readyOffset : 0,
        q: debouncedSearch,
        status: readyFilter,
        groupBy: readyGroupMode,
      });
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshQueue();
  }, [personaLens]);

  useEffect(() => {
    if (!queue) {
      return;
    }
    void refreshReadyPage({
      offset: readyOffset,
      q: debouncedSearch,
      status: readyFilter,
      groupBy: readyGroupMode,
    });
  }, [readyOffset, debouncedSearch, readyFilter, readyGroupMode]);

  useEffect(() => {
    if (showAuditProof) {
      void refreshOutboxPage(outboxOffset);
    }
  }, [showAuditProof, outboxOffset]);

  async function handleRatifyCohortBarrier(): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can publish and seal the catalog cohort.");
      return;
    }
    if (!barrierStatus || !barrierStatus.ready_to_ratify) {
      setErrorBanner(barrierStatus?.blocker_summary ?? "Resolve open items before publishing.");
      return;
    }
    setSealingCohort(true);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      const res = await postRatifyTenantCohort(personaLens, {
        expectedCohortEtag: barrierStatus.cohort_etag,
        stewardNote: stewardSealNote.trim(),
      });
      setBarrierStatus(res.barrier_status);
      const out = res.outcome;
      setShowPublishSheet(false);
      setStewardSealNote("");
      setStatusToast(
        out.idempotent_replay
          ? `Catalog already published (Ed25519 seal ${out.cohort_seal_id.slice(0, 8)}…).`
          : `Published ${out.committed_jobs_count} brochure(s) with Ed25519 seal (${out.cohort_seal_id.slice(0, 8)}…) · ${out.emitted_outbox_rows_count} compiler receipt(s) queued.`
      );
      await refreshQueue(true);
    } catch (err) {
      if (err instanceof ApiHttpError && err.status === 409) {
        setErrorBanner(`Cohort state changed before publish — refreshing latest status…`);
        setShowPublishSheet(false);
        await refreshQueue(true);
      } else {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setSealingCohort(false);
    }
  }

  async function handleExcludeCorruptJob(jobId: string, filename: string): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can exclude corrupt files.");
      return;
    }
    const reason = (excludeReasonByJob[jobId] ?? `Steward verified exclusion of corrupt file ${filename}`).trim();
    if (!reason) {
      setErrorBanner("Enter a short exclusion reason before signing.");
      return;
    }
    setExcludingJobId(jobId);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      const res = await postExcludeCorruptJob(personaLens, jobId, reason);
      setBarrierStatus(res.barrier_status);
      setStatusToast(`Excluded "${filename}" with WORM audit receipt (${res.exclusion.worm_event_id.slice(0, 8)}…).`);
      await refreshQueue(true);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setExcludingJobId(null);
    }
  }

  async function handleRunStageW5(): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can run catalog triage.");
      return;
    }
    setRunningW5(true);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      let totalEvaluated = 0;
      let totalGreen = 0;
      let totalAmber = 0;
      let escalatedKeda = false;
      let kedaEnqueued = 0;

      // Fork F2=A: <=100 PDFs finish in 1 fast <1s wave; >100 PDFs auto-escalate to KEDA in PG16
      // (waking GlobalActivityPill) or run bounded <=100 waves locally without timing out.
      for (let wave = 1; wave <= 20; wave += 1) {
        const res = await postRunCorpusTriage(personaLens, {
          includeGreen: false,
          maxItems: 100,
          executionMode: "AUTO",
        });
        setQueue(res.queue);
        seedInteractiveState(res.queue, wave > 1);
        if (res.execution_mode === "KEDA_ACA_JOB") {
          escalatedKeda = true;
          kedaEnqueued = res.enqueued_count ?? 0;
          notifySupplyBatchActivityStarted(res.batch_id ?? res.affected_batch_ids?.[0] ?? null);
          break;
        }
        totalEvaluated += res.report.evaluated_count;
        totalGreen += res.report.green_auto_staged_count;
        totalAmber += res.report.amber_parked_count;
        if (!res.has_more_pending || res.report.evaluated_count === 0) {
          break;
        }
      }

      const [bRes, oRes] = await Promise.all([
        fetchCohortBarrierStatus(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("fetchCohortBarrierStatusAfterW5", err, { quietConsoleOnly: true });
          return null;
        }),
        fetchSupplyOutboxSummary(personaLens, { limit: OUTBOX_PAGE_SIZE, offset: 0 }).catch((err: unknown) => {
          reportUiDiagnosticError("fetchSupplyOutboxSummaryAfterW5", err, { quietConsoleOnly: true });
          return null;
        }),
      ]);
      if (bRes) setBarrierStatus(bRes);
      if (oRes) setOutboxSummary(oRes);
      await refreshReadyPage({ offset: 0 });
      setStatusToast(
        escalatedKeda
          ? `Queued ${kedaEnqueued} brochure(s) on background triage worker (track live progress in bottom-right pill).`
          : `Checked ${totalEvaluated} brochure(s) at ₹0 · ${totalGreen} ready · ${totalAmber} need review.`
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setRunningW5(false);
    }
  }

  async function handleResolveOverlapCluster(cluster: TriageClusterConflictGroupViewDto): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can sign overlap decisions.");
      return;
    }
    const mode = selectedModeByCluster[cluster.cluster_key] ?? cluster.recommended_mode;
    const primaryJobId = primaryJobByCluster[cluster.cluster_key] ?? cluster.candidates[0]?.job_id;
    setResolvingKey(cluster.cluster_key);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      const allOpenClusters = queue?.amber_overlap_clusters ?? [];
      const items = cluster.candidates.map((cand) => {
        const baseSlices = overlapSlicesDraftByJob[cand.job_id] ?? cand.proposal?.proposed_slices ?? [];
        const demotedSiblingClusters = findDemotedSiblingC1Clusters(cand, cluster.cluster_key, allOpenClusters);
        const resolvedSlices: ProposedArtifactSliceDto[] = baseSlices.map((sl) => {
          const isTargetC1 =
            sl.target_family_code.toUpperCase() === cluster.target_family_code.toUpperCase() &&
            sl.slice_role === "C1_GENERATIVE_MASTER";
          if (!isTargetC1) {
            if (
              sl.slice_role === "C1_GENERATIVE_MASTER" &&
              demotedSiblingClusters.has(sl.target_family_code.toUpperCase())
            ) {
              return {
                ...sl,
                slice_role: "C1_SUMMARY_COMPANION" as SliceAuthorityRoleCode,
                authority_vector: defaultAuthorityVectorForRole("C1_SUMMARY_COMPANION"),
              };
            }
            return sl;
          }
          if (mode === "MODE_1_PRIMARY_AND_SUMMARY" || mode === "MODE_3_SUPERSEDE_PRIOR") {
            const nextRole: SliceAuthorityRoleCode =
              cand.job_id === primaryJobId ? "C1_GENERATIVE_MASTER" : "C1_SUMMARY_COMPANION";
            return {
              ...sl,
              slice_role: nextRole,
              authority_vector: defaultAuthorityVectorForRole(nextRole),
              variant_partition_key: "ROOT",
            };
          }
          if (mode === "MODE_2_VARIANT_PARTITION") {
            const pKey = (partitionByJob[cand.job_id] || cand.job_id.slice(0, 8)).trim().toUpperCase();
            return {
              ...sl,
              slice_role: "C1_GENERATIVE_MASTER" as SliceAuthorityRoleCode,
              variant_partition_key: pKey || "VARIANT",
            };
          }
          const cousinCode = (cousinFamilyByJob[cand.job_id] || sl.target_family_code).trim().toUpperCase();
          return {
            ...sl,
            target_family_code: cousinCode,
            variant_partition_key: "ROOT",
            slice_role: "C1_GENERATIVE_MASTER" as SliceAuthorityRoleCode,
            cousin_taxonomy_edge_hint: {
              relation: "COUSIN_FAMILY",
              parent_family_code: cluster.target_family_code,
              cousin_family_code: cousinCode,
            },
          };
        });
        return {
          job_id: cand.job_id,
          artifact_id: cand.artifact_id,
          extraction_gen: cand.extraction_gen,
          slices: resolvedSlices,
        };
      });

      const supersededIds =
        mode === "MODE_3_SUPERSEDE_PRIOR" ? cluster.existing_active_slices.map((e) => e.slice_id) : [];

      const resp = await postResolveStewardTriage(personaLens, {
        resolution_mode: mode,
        items,
        expected_family_epochs: cluster.current_family_epochs,
        superseded_slice_ids: supersededIds,
      });
      setStatusToast(
        `Approved ${cluster.target_family_code} (${resp.committed_slices.length} slice(s) signed with Ed25519).`
      );
      setOverlapSlicesDraftByJob((prev) => {
        const next = { ...prev };
        for (const c of cluster.candidates) delete next[c.job_id];
        return next;
      });
      await refreshQueue();
    } catch (err) {
      const occ = evaluateSupplyEpochOccConflict(err, `Cluster ${cluster.target_family_code}`);
      if (occ) {
        setOccConflict(occ);
      } else {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setResolvingKey(null);
    }
  }

  async function handleCommitSingleCard(card: TriageQueueItemCardDto): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can approve slices.");
      return;
    }
    const draft = singleSlicesDraft[card.job_id] ?? card.proposal?.proposed_slices ?? [];
    if (draft.length === 0) {
      setErrorBanner("At least one product slice is required.");
      return;
    }
    setResolvingKey(card.job_id);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      const normalizedDraft = draft.map((sl) => ({
        ...sl,
        target_family_code: sl.target_family_code.trim().toUpperCase(),
        variant_partition_key: (sl.variant_partition_key || "ROOT").trim().toUpperCase() || "ROOT",
      }));
      const expectedEpochs: Record<string, number> = {};
      for (const sl of normalizedDraft) {
        if (sl.target_family_code) {
          expectedEpochs[sl.target_family_code] = queue?.current_family_epochs[sl.target_family_code] ?? 0;
        }
      }
      const resp = await postResolveStewardTriage(personaLens, {
        resolution_mode: "SINGLE_ARTIFACT_SLICE_PIN",
        items: [
          {
            job_id: card.job_id,
            artifact_id: card.artifact_id,
            extraction_gen: card.extraction_gen,
            slices: normalizedDraft,
          },
        ],
        expected_family_epochs: expectedEpochs,
      });
      setStatusToast(`Approved ${card.original_filename} (${resp.committed_slices.length} slice(s) signed).`);
      await refreshQueue();
    } catch (err) {
      const occ = evaluateSupplyEpochOccConflict(err, `Single-Artifact Commit (${card.original_filename})`);
      if (occ) {
        setOccConflict(occ);
      } else {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setResolvingKey(null);
    }
  }

  function updateSingleSliceField(jobId: string, sliceIdx: number, patch: Partial<ProposedArtifactSliceDto>): void {
    setSingleSlicesDraft((prev) => {
      const cur = prev[jobId] ?? [];
      return { ...prev, [jobId]: cur.map((s, idx) => (idx === sliceIdx ? { ...s, ...patch } : s)) };
    });
  }

  function addSingleSlice(jobId: string, totalUnits: number): void {
    setSingleSlicesDraft((prev) => ({
      ...prev,
      [jobId]: [...(prev[jobId] ?? []), createBlankDraftSlice(totalUnits)],
    }));
  }

  function removeSingleSlice(jobId: string, sliceIdx: number): void {
    setSingleSlicesDraft((prev) => {
      const cur = prev[jobId] ?? [];
      if (cur.length <= 1) return prev;
      return { ...prev, [jobId]: cur.filter((_, idx) => idx !== sliceIdx) };
    });
  }

  function updateOverlapSliceField(
    card: TriageQueueItemCardDto,
    sliceIdx: number,
    patch: Partial<ProposedArtifactSliceDto>
  ): void {
    setOverlapSlicesDraftByJob((prev) => {
      const cur = prev[card.job_id] ?? card.proposal?.proposed_slices ?? [];
      return {
        ...prev,
        [card.job_id]: cur.map((s, idx) => (idx === sliceIdx ? { ...s, ...patch } : s)),
      };
    });
  }

  function addOverlapSlice(card: TriageQueueItemCardDto): void {
    setOverlapSlicesDraftByJob((prev) => {
      const cur = prev[card.job_id] ?? card.proposal?.proposed_slices ?? [];
      return {
        ...prev,
        [card.job_id]: [...cur, createBlankDraftSlice(card.total_units)],
      };
    });
  }

  function removeOverlapSlice(card: TriageQueueItemCardDto, sliceIdx: number): void {
    setOverlapSlicesDraftByJob((prev) => {
      const cur = prev[card.job_id] ?? card.proposal?.proposed_slices ?? [];
      if (cur.length <= 1) return prev;
      return {
        ...prev,
        [card.job_id]: cur.filter((_, idx) => idx !== sliceIdx),
      };
    });
  }

  async function handleAskOrRepropose(card: TriageQueueItemCardDto, isOverlapCandidate: boolean): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can invoke Ask / Re-propose.");
      return;
    }
    const instr = (askDraftByJob[card.job_id] ?? "").trim();
    if (instr.length < 3) {
      setAskErrorByJob((prev) => ({ ...prev, [card.job_id]: "Enter at least 3 characters describing your triage question or split request." }));
      return;
    }
    setAskBusyJobId(card.job_id);
    setAskErrorByJob((prev) => {
      const next = { ...prev };
      delete next[card.job_id];
      return next;
    });
    try {
      const res = await postAskOrReproposeStewardTriage(personaLens, {
        job_id: card.job_id,
        steward_instruction: instr,
      });
      const clonedSlices = res.proposed_slices.map((sl: ProposedArtifactSliceDto) => ({
        ...sl,
        unit_indices: [...sl.unit_indices],
      }));
      if (isOverlapCandidate) {
        setOverlapSlicesDraftByJob((prev) => ({ ...prev, [card.job_id]: clonedSlices }));
        setExpandedOverlapEditorJobId(card.job_id);
      } else {
        setSingleSlicesDraft((prev) => ({ ...prev, [card.job_id]: clonedSlices }));
      }
      setAskRevisionByJob((prev) => ({ ...prev, [card.job_id]: (prev[card.job_id] ?? 0) + 1 }));
      setAskResultByJob((prev) => ({
        ...prev,
        [card.job_id]: {
          answer_summary: res.answer_summary,
          triage_tier: res.triage_tier,
          w3c_trace_id: res.w3c_trace_id,
        },
      }));
      setStatusToast(
        isOverlapCandidate
          ? `Unsaved draft updated for ${card.original_filename} — review and click Approve & Sign to commit.`
          : `Unsaved draft updated for ${card.original_filename} — review and click Save & Approve to commit.`
      );
    } catch (err) {
      setAskErrorByJob((prev) => ({
        ...prev,
        [card.job_id]: err instanceof Error ? err.message : String(err),
      }));
    } finally {
      setAskBusyJobId(null);
    }
  }

  function openGreenSliceEditor(card: TriageQueueItemCardDto): void {
    if (editingGreenJobId === card.job_id) {
      setEditingGreenJobId(null);
      return;
    }
    const seed =
      card.committed_slices.length > 0
        ? card.committed_slices.map((s) => committedSliceToDraft(s))
        : [createBlankDraftSlice(card.total_units)];
    setGreenSlicesDraft((prev) => ({ ...prev, [card.job_id]: seed }));
    setEditingGreenJobId(card.job_id);
  }

  function updateGreenSliceField(jobId: string, sliceIdx: number, patch: Partial<ProposedArtifactSliceDto>): void {
    setGreenSlicesDraft((prev) => {
      const cur = prev[jobId] ?? [];
      return { ...prev, [jobId]: cur.map((s, idx) => (idx === sliceIdx ? { ...s, ...patch } : s)) };
    });
  }

  function addGreenSlice(jobId: string, totalUnits: number): void {
    setGreenSlicesDraft((prev) => ({
      ...prev,
      [jobId]: [...(prev[jobId] ?? []), createBlankDraftSlice(totalUnits)],
    }));
  }

  function removeGreenSlice(jobId: string, sliceIdx: number): void {
    setGreenSlicesDraft((prev) => {
      const cur = prev[jobId] ?? [];
      if (cur.length <= 1) return prev;
      return { ...prev, [jobId]: cur.filter((_, idx) => idx !== sliceIdx) };
    });
  }

  async function handleSaveEditedGreenCard(card: TriageQueueItemCardDto): Promise<void> {
    if (!canRatifyTriagePin) {
      setErrorBanner("Only Catalog Steward can update staged slices.");
      return;
    }
    const draft = greenSlicesDraft[card.job_id] ?? [];
    if (draft.length === 0) {
      setErrorBanner("At least one slice is required.");
      return;
    }
    setResolvingKey(card.job_id);
    setErrorBanner(null);
    setStatusToast(null);
    try {
      const expectedEpochs: Record<string, number> = {};
      const nextKeys = new Set<string>();
      for (const sl of draft) {
        const fam = sl.target_family_code.trim().toUpperCase();
        const part = (sl.variant_partition_key || "ROOT").trim().toUpperCase() || "ROOT";
        if (fam) expectedEpochs[fam] = queue?.current_family_epochs[fam] ?? 0;
        nextKeys.add(`${fam}::${part}::${sl.slice_role}`);
      }
      const supersededIds: string[] = [];
      for (const prior of card.committed_slices) {
        const fam = prior.target_family_code.trim().toUpperCase();
        const part = (prior.variant_partition_key || "ROOT").trim().toUpperCase() || "ROOT";
        if (fam) expectedEpochs[fam] = queue?.current_family_epochs[fam] ?? 0;
        if (!nextKeys.has(`${fam}::${part}::${prior.slice_role}`)) {
          supersededIds.push(prior.slice_id);
        }
      }
      const normalizedDraft = draft.map((sl) => ({
        ...sl,
        target_family_code: sl.target_family_code.trim().toUpperCase(),
        variant_partition_key: (sl.variant_partition_key || "ROOT").trim().toUpperCase() || "ROOT",
      }));
      const resp = await postResolveStewardTriage(personaLens, {
        resolution_mode: "SINGLE_ARTIFACT_SLICE_PIN",
        items: [
          {
            job_id: card.job_id,
            artifact_id: card.artifact_id,
            extraction_gen: card.extraction_gen,
            slices: normalizedDraft,
          },
        ],
        expected_family_epochs: expectedEpochs,
        superseded_slice_ids: supersededIds,
        steward_note: "Pre-#07 Steward slice update",
      });
      setEditingGreenJobId(null);
      setStatusToast(`Updated ${card.original_filename} (${resp.committed_slices.length} slice(s) re-signed).`);
      await refreshQueue(true);
    } catch (err) {
      if (err instanceof ApiHttpError && err.status === 409) {
        setErrorBanner("Family changed while editing — reloading…");
        await refreshQueue();
      } else {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setResolvingKey(null);
    }
  }

  const counts = queue?.counts;
  const pendingW5 = counts?.pending_w5_count ?? 0;
  const overlapsAll = queue?.amber_overlap_clusters ?? [];
  const singlesAll = queue?.amber_single_cards ?? [];
  const blockingErrors = barrierStatus?.blocking_error_jobs ?? [];

  const qNorm = deckSearch.trim().toLowerCase();
  const overlapsFiltered = qNorm
    ? overlapsAll.filter(
        (cl) =>
          cl.target_family_code.toLowerCase().includes(qNorm) ||
          cl.candidates.some((c) => c.original_filename.toLowerCase().includes(qNorm))
      )
    : overlapsAll;

  const singlesFiltered = qNorm
    ? singlesAll.filter(
        (c) =>
          c.original_filename.toLowerCase().includes(qNorm) ||
          (c.proposal?.proposed_slices ?? []).some((s) => s.target_family_code.toLowerCase().includes(qNorm))
      )
    : singlesAll;

  const totalSinglePages = Math.max(1, Math.ceil(singlesFiltered.length / SINGLES_PAGE_SIZE));
  const safeSinglePage = Math.min(singlePage, totalSinglePages);
  const visibleSingles = singlesFiltered.slice(
    (safeSinglePage - 1) * SINGLES_PAGE_SIZE,
    safeSinglePage * SINGLES_PAGE_SIZE
  );

  // Server-paginated Ready list (`GET /triage-queue/ready`, Part 2D `1,000+`-file scale)
  const readyItems = readyPageSnap?.items ?? [];
  const readyTotalCount = readyPageSnap?.total_count ?? counts?.green_staged_count ?? 0;
  const pendingGreenCount = readyPageSnap?.staged_count ?? barrierStatus?.counts.staged_ready_count ?? 0;
  const publishedGreenCount = readyPageSnap?.sealed_count ?? barrierStatus?.counts.committed_regime_1_count ?? 0;
  const readyFilteredCount = readyPageSnap?.filtered_count ?? readyItems.length;
  const readyCurrentPage = Math.floor(readyOffset / READY_PAGE_SIZE) + 1;
  const totalGreenPages = Math.max(1, Math.ceil(readyFilteredCount / READY_PAGE_SIZE));

  const stagedReady = barrierStatus?.counts.staged_ready_count ?? pendingGreenCount;
  const sealedCount = barrierStatus?.counts.committed_regime_1_count ?? publishedGreenCount;
  const amberCount = barrierStatus?.counts.awaiting_triage_count ?? (overlapsAll.length + singlesAll.length);
  const corruptCount = barrierStatus?.counts.unexcluded_error_count ?? blockingErrors.length;
  const readyToPublish = Boolean(barrierStatus?.ready_to_ratify);
  const allPublished = !readyToPublish && amberCount === 0 && corruptCount === 0 && stagedReady === 0 && sealedCount > 0;

  return (
    <div data-testid="review-publish-studio" style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* Alerts (Auto-dismissing Toast + Dismissible Error Banner) */}
      {statusToast && (
        <div
          style={{
            padding: "11px 14px",
            borderRadius: "12px",
            background: "#E8F8EE",
            color: "#15803D",
            fontSize: "13px",
            fontWeight: 500,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <span>{statusToast}</span>
          <button
            type="button"
            aria-label="Dismiss notice"
            onClick={() => setStatusToast(null)}
            style={{ background: "transparent", border: "none", color: "#15803D", cursor: "pointer", display: "inline-flex", padding: "2px" }}
          >
            <CloseIcon size={14} />
          </button>
        </div>
      )}
      {errorBanner && (
        <div
          role="alert"
          style={{
            padding: "11px 14px",
            borderRadius: "12px",
            background: "#FEF2F2",
            border: "1px solid rgba(215,0,21,0.2)",
            color: "#D70015",
            fontSize: "13px",
            fontWeight: 500,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <span>{errorBanner}</span>
          <button
            type="button"
            aria-label="Dismiss alert"
            onClick={() => setErrorBanner(null)}
            style={{ background: "transparent", border: "none", color: "#D70015", cursor: "pointer", display: "inline-flex", padding: "2px" }}
          >
            <CloseIcon size={14} />
          </button>
        </div>
      )}

      {occConflict && (
        <SupplyOccRebaseBanner
          conflict={occConflict}
          isReloading={loading}
          onReloadSnapshot={() => {
            setOccConflict(null);
            void refreshQueue(true);
          }}
          onDismiss={() => setOccConflict(null)}
        />
      )}

      {/* 1B. Zero-OCR Re-Triage Existing Corpus Controls (N01..N03) */}
      <details class="ap-details" data-testid="retriage-existing-corpus-drawer">
        <summary>
          <span>Re-Triage Existing Corpus (₹0 OCR Spend · Diff &amp; Commit)</span>
          <span class="ap-chevron" style={{ color: "#6E6E73" }}>
            <ChevronRightIcon size={14} />
          </span>
        </summary>
        <div style={{ marginTop: "12px" }}>
          <CatalogReTriageControlsPanel
            activeRunId={reTriageRunId}
            diffView={reTriageDiff}
            isRunning={reTriageBusy}
            isCommitting={reTriageCommitBusy}
            errorMessage={errorBanner}
            onTriggerReanalysis={async (params) => {
              setReTriageBusy(true);
              setErrorBanner(null);
              try {
                const triggered = await postTriggerTriageReanalysis(personaLens, {
                  includeAlreadyTriaged: params.includeAlreadyTriaged,
                  minConfidenceBps: params.minConfidenceBps,
                  rationale: params.rationale,
                });
                setReTriageRunId(triggered.reanalysis_run_id);
                const diff = await fetchTriageReanalysisDiff(personaLens, triggered.reanalysis_run_id);
                setReTriageDiff(diff);
              } catch (err) {
                setErrorBanner(err instanceof Error ? err.message : String(err));
              } finally {
                setReTriageBusy(false);
              }
            }}
            onCommitReanalysis={async (params) => {
              setReTriageCommitBusy(true);
              setErrorBanner(null);
              try {
                const res = await postCommitTriageReanalysis(personaLens, params.runId, {
                  acceptedCandidateIds: params.acceptedCandidateIds,
                  rejectedCandidateIds: params.rejectedCandidateIds,
                  stewardNote: params.stewardNote,
                });
                setStatusToast(
                  `Committed ${res.committed_count} re-triage diff(s), rejected ${res.rejected_count}.`
                );
                setReTriageDiff(null);
                await refreshQueue(true);
              } catch (err) {
                const occ = evaluateSupplyEpochOccConflict(err, "Commit Re-Triage Diffs");
                if (occ) {
                  setOccConflict(occ);
                } else {
                  setErrorBanner(err instanceof Error ? err.message : String(err));
                }
              } finally {
                setReTriageCommitBusy(false);
              }
            }}
            onCompareOverlapSideBySide={(artifactId) => {
              onInspectArtifactInStudio(artifactId, artifactId);
            }}
          />
        </div>
      </details>

      {/* 1. UNIFIED PUBLISH BANNER (Single Calm Bar — Replaces 2 Duplicate Pill Stacks!) */}
      <section class="ap-card" data-testid="unified-publish-banner" style={{ padding: "18px 20px" }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "14px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "14px", minWidth: 0 }}>
            <div
              style={{
                width: "40px",
                height: "40px",
                borderRadius: "999px",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
                background: readyToPublish || allPublished ? "#E8F8EE" : "#FEF3C7",
                color: readyToPublish || allPublished ? "#16A34A" : "#B45309",
              }}
            >
              {readyToPublish || allPublished ? <CheckCircleIcon size={20} /> : <AlertIcon size={20} />}
            </div>
            <div style={{ minWidth: 0 }}>
              <div class="ap-tabular" style={{ fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
                {readyToPublish
                  ? `All ${stagedReady} brochures ready to publish`
                  : allPublished
                  ? `Published · ${sealedCount} brochures active`
                  : `${amberCount + corruptCount} item(s) need review · ${stagedReady + sealedCount} ready`}
                <GlossarySup term="STAGE_W5_TRIAGE" />
              </div>
              <div class="ap-tabular" style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "2px" }}>
                {overlapsAll.length} overlaps · {singlesAll.length} splits · {corruptCount} corrupt
                {pendingW5 > 0 ? ` · ${pendingW5} new awaiting triage` : ""}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            {!canRatifyTriagePin && (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: "12px", color: "#6E6E73", background: "#F5F5F7", padding: "5px 10px", borderRadius: "999px" }}>
                <LockIcon size={12} />
                <span>Read-Only Lens</span>
              </span>
            )}
            {pendingW5 > 0 && canRatifyTriagePin && (
              <button
                type="button"
                disabled={runningW5}
                onClick={() => void handleRunStageW5()}
                class="ap-btn ap-btn-primary ap-btn-sm"
              >
                {runningW5 ? "Checking…" : `Run Triage (${pendingW5})`}
              </button>
            )}
            <button
              type="button"
              onClick={() => void refreshQueue(true)}
              disabled={loading}
              class="ap-btn ap-btn-ghost ap-btn-sm"
              aria-label="Refresh queue and cohort status"
              title="Refresh queue & cohort status"
            >
              <RefreshIcon size={14} />
            </button>
            {onOpenGlossary && (
              <button
                type="button"
                data-testid="glossary-open-btn"
                onClick={onOpenGlossary}
                class="ap-btn ap-btn-ghost ap-btn-sm"
                aria-label="Open Plain-English Engineering Glossary"
                title="Plain-English Engineering Glossary"
              >
                <HelpIcon size={14} />
              </button>
            )}
            <button
              type="button"
              data-testid="audit-proof-toggle-btn"
              onClick={() => setShowAuditProof((v) => !v)}
              class="ap-btn ap-btn-ghost ap-btn-sm"
            >
              <span>Audit Proof</span>
              <span class={`ap-chevron${showAuditProof ? " open" : ""}`}>
                <ChevronRightIcon size={12} />
              </span>
            </button>
            <button
              type="button"
              data-testid="publish-catalog-btn"
              disabled={!canRatifyTriagePin || !readyToPublish || sealingCohort}
              onClick={() => setShowPublishSheet(true)}
              class={readyToPublish ? "ap-btn ap-btn-green" : "ap-btn ap-btn-ghost"}
            >
              {sealingCohort ? "Publishing…" : allPublished ? "Published ✓" : "Publish Catalog"}
            </button>
          </div>
        </div>

        {/* Inline Corrupt-File Exclusion Row (Only shown when corrupt blockers exist!) */}
        {blockingErrors.length > 0 && (
          <div style={{ marginTop: "14px", paddingTop: "14px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", flexDirection: "column", gap: "8px" }}>
            <div style={{ fontSize: "12px", fontWeight: 600, color: "#D70015" }}>
              Corrupt / Rejected Files Blocking Publish ({blockingErrors.length})
            </div>
            {blockingErrors.map((bj) => (
              <div
                key={bj.job_id}
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "8px",
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#FEF2F2",
                }}
              >
                <div style={{ fontSize: "12.5px" }}>
                  <strong style={{ color: "#1D1D1F" }}>{bj.original_filename}</strong>{" "}
                  <span style={{ color: "#D70015", fontSize: "11.5px" }}>({bj.error_code ?? bj.status})</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <input
                    type="text"
                    class="ap-input"
                    style={{ width: "220px", fontSize: "12px", padding: "5px 9px", background: "#FFFFFF" }}
                    value={excludeReasonByJob[bj.job_id] ?? ""}
                    placeholder="Reason for WORM exclusion…"
                    disabled={!canRatifyTriagePin}
                    onInput={(e) =>
                      setExcludeReasonByJob((prev) => ({
                        ...prev,
                        [bj.job_id]: (e.target as HTMLInputElement).value,
                      }))
                    }
                  />
                  <button
                    type="button"
                    data-testid="exclude-corrupt-btn"
                    disabled={!canRatifyTriagePin || excludingJobId === bj.job_id}
                    onClick={() => void handleExcludeCorruptJob(bj.job_id, bj.original_filename)}
                    class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                  >
                    {excludingJobId === bj.job_id ? "Excluding…" : "Exclude File"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Collapsible Audit Proof Drawer (100% Ed25519 / ETag / 5-Species Outbox 1 click away!) */}
        {showAuditProof && (
          <div
            data-testid="audit-proof-drawer"
            style={{
              marginTop: "14px",
              paddingTop: "14px",
              borderTop: "1px solid rgba(0,0,0,0.06)",
              display: "flex",
              flexDirection: "column",
              gap: "12px",
              fontSize: "12px",
            }}
          >
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "10px" }}>
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                <div style={{ color: "#6E6E73", fontSize: "11px" }}>
                  Release Policy
                  <GlossarySup term="COHORT_BARRIER" />
                  <GlossarySup term="SINGLE_ITEM_STP" />
                </div>
                <div style={{ fontFamily: "var(--ap-mono)", fontWeight: 600, marginTop: "3px" }}>
                  {barrierStatus?.batch_release_policy ?? "COHORT_BARRIER"}
                </div>
              </div>
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                <div style={{ color: "#6E6E73", fontSize: "11px" }}>Cohort ETag (CAS Concurrency Lock)</div>
                <div style={{ fontFamily: "var(--ap-mono)", fontWeight: 600, marginTop: "3px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {barrierStatus?.cohort_etag ?? "—"}
                </div>
              </div>
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                <div style={{ color: "#6E6E73", fontSize: "11px" }}>
                  Compiler Outbox (5-Species ≤ 32 KB)
                  <GlossarySup term="BATCH_BARRIER_OUTBOX" />
                  <GlossarySup term="FIVE_SPECIES_OUTBOX" />
                </div>
                <div class="ap-tabular" style={{ fontWeight: 600, marginTop: "3px" }}>
                  {outboxSummary?.total_count ?? counts?.outbox_rows_emitted_count ?? 0} total ·{" "}
                  {outboxSummary?.pending_count ?? 0} pending
                </div>
              </div>
            </div>

            {barrierStatus && barrierStatus.recent_manifest_pins.length > 0 && (
              <div>
                <div style={{ fontWeight: 600, color: "#1D1D1F", marginBottom: "6px" }}>
                  Signed Ed25519 Seal Receipts ({barrierStatus.recent_manifest_pins.length})
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "5px" }}>
                  {barrierStatus.recent_manifest_pins.slice(0, 5).map((r) => (
                    <div
                      key={r.manifest_pin_id}
                      class="ap-tabular"
                      style={{
                        padding: "8px 10px",
                        borderRadius: "8px",
                        background: "#F5F5F7",
                        display: "flex",
                        justifyContent: "space-between",
                        gap: "10px",
                        flexWrap: "wrap",
                      }}
                    >
                      <span>
                        <strong>{r.steward_display}</strong> · {r.committed_job_count} files · batch{" "}
                        <code style={{ fontFamily: "var(--ap-mono)" }}>{r.batch_id.slice(0, 8)}…</code>
                      </span>
                      <code style={{ fontFamily: "var(--ap-mono)", color: "#6E6E73" }}>
                        sig {r.ed25519_sig_hex.slice(0, 14)}… · {r.ratified_at_utc.slice(0, 19).replace("T", " ")}Z
                      </code>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div style={{ fontWeight: 600, color: "#1D1D1F", marginBottom: "6px" }}>
                Recent 5-Species Outbox Events (3-Way Delta
                <GlossarySup term="THREE_WAY_DELTA" />)
              </div>
              {!outboxSummary || outboxSummary.recent_rows.length === 0 ? (
                <div style={{ color: "#6E6E73", padding: "8px 10px", background: "#F5F5F7", borderRadius: "8px" }}>
                  Zero outbox events emitted yet — events are written atomically when you click Publish Catalog.
                </div>
              ) : (
                <div style={{ overflowX: "auto" }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "11.5px" }}>
                    <thead>
                      <tr style={{ textAlign: "left", color: "#6E6E73", borderBottom: "1px solid rgba(0,0,0,0.08)" }}>
                        <th style={{ padding: "6px 8px" }}>Seq</th>
                        <th style={{ padding: "6px 8px" }}>Species</th>
                        <th style={{ padding: "6px 8px" }}>Family</th>
                        <th style={{ padding: "6px 8px" }}>Delta</th>
                        <th style={{ padding: "6px 8px" }}>Payload</th>
                      </tr>
                    </thead>
                    <tbody>
                      {outboxSummary.recent_rows.map((ob) => (
                        <tr key={ob.outbox_seq} style={{ borderBottom: "1px solid rgba(0,0,0,0.05)" }}>
                          <td class="ap-tabular" style={{ padding: "6px 8px", fontWeight: 600 }}>#{ob.outbox_seq}</td>
                          <td style={{ padding: "6px 8px" }} title={ob.event_type}>
                            {humanizeOutboxSpecies(ob.event_type)}
                          </td>
                          <td style={{ padding: "6px 8px", fontWeight: 600 }}>{ob.target_family_code}</td>
                          <td style={{ padding: "6px 8px", color: "#6E6E73" }} title={ob.delta_kind}>
                            {humanizeDeltaKind(ob.delta_kind)}
                          </td>
                          <td class="ap-tabular" style={{ padding: "6px 8px", color: "#6E6E73" }}>{ob.payload_bytes} B</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {((outboxSummary.filtered_count ?? outboxSummary.total_count) > OUTBOX_PAGE_SIZE || outboxOffset > 0) && (
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "8px", fontSize: "11.5px", color: "#6E6E73" }}>
                      <span class="ap-tabular">
                        Showing {outboxOffset + 1}–{outboxOffset + outboxSummary.recent_rows.length} of{" "}
                        {outboxSummary.filtered_count ?? outboxSummary.total_count}
                      </span>
                      <div style={{ display: "flex", gap: "6px" }}>
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          disabled={outboxOffset <= 0 || outboxLoading}
                          onClick={() => setOutboxOffset((o) => Math.max(0, o - OUTBOX_PAGE_SIZE))}
                        >
                          Prev
                        </button>
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          disabled={!outboxSummary.has_more || outboxLoading}
                          onClick={() => setOutboxOffset((o) => o + OUTBOX_PAGE_SIZE)}
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {/* 2. SINGLE SEGMENTED CONTROL + INLINE SEARCH (Zero Duplicate Jump-Pill Strip!) */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "12px" }}>
        <div class="ap-seg" role="tablist" aria-label="Review and Publish decks">
          <button
            type="button"
            role="tab"
            aria-selected={activeDeckTab === "overlaps"}
            class={`ap-seg-btn ap-tabular${activeDeckTab === "overlaps" ? " active" : ""}`}
            onClick={() => setActiveDeckTab("overlaps")}
          >
            Overlaps ({overlapsFiltered.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeDeckTab === "singles"}
            class={`ap-seg-btn ap-tabular${activeDeckTab === "singles" ? " active" : ""}`}
            onClick={() => setActiveDeckTab("singles")}
          >
            Splits &amp; Edits ({singlesFiltered.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeDeckTab === "green"}
            class={`ap-seg-btn ap-tabular${activeDeckTab === "green" ? " active" : ""}`}
            onClick={() => setActiveDeckTab("green")}
          >
            Ready ({debouncedSearch || readyFilter !== "all" ? readyFilteredCount : readyTotalCount})
          </button>
        </div>

        <input
          type="search"
          data-search-input="true"
          class="ap-input"
          value={deckSearch}
          placeholder="Search family or filename… (/)"
          onInput={(e) => {
            setDeckSearch((e.target as HTMLInputElement).value);
          }}
          style={{ width: "min(280px, 100%)", background: "#FFFFFF" }}
        />
      </div>

      {/* 3A. OVERLAPS DECK (Calm White Cards w/ 3px Amber Stripe & Detail Score Bars) */}
      {activeDeckTab === "overlaps" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          {overlapsFiltered.length === 0 ? (
            <div class="ap-card" style={{ padding: "24px", textAlign: "center", fontSize: "13px", color: "#6E6E73" }}>
              {overlapsAll.length === 0
                ? "Zero overlapping brochure conflicts — every product family has clear ownership."
                : "No overlap clusters match your search."}
            </div>
          ) : (
            overlapsFiltered.map((cluster) => {
              const mode = selectedModeByCluster[cluster.cluster_key] ?? cluster.recommended_mode;
              const primaryJobId = primaryJobByCluster[cluster.cluster_key] ?? cluster.candidates[0]?.job_id;
              const busy = resolvingKey === cluster.cluster_key;
              const maxScore = Math.max(
                1,
                ...cluster.candidates.map(
                  (c) => pickSliceForClusterFamily(c, cluster.target_family_code)?.density_score.score_points ?? 0
                )
              );

              return (
                <article
                  key={cluster.cluster_key}
                  class="ap-card ap-card-amber"
                  style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "14px" }}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "12px" }}>
                    <div>
                      <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#B45309", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                        Overlap Decision · Family {cluster.target_family_code}
                        <GlossarySup term="OVERLAP_CLUSTER" />
                      </div>
                      <h3 style={{ margin: "3px 0 0 0", fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
                        {summarizeRecommendation(cluster)}
                      </h3>
                    </div>
                    <button
                      type="button"
                      disabled={!canRatifyTriagePin || busy}
                      onClick={() => void handleResolveOverlapCluster(cluster)}
                      class="ap-btn ap-btn-primary ap-btn-sm"
                    >
                      {busy ? "Signing…" : "Approve & Sign"}
                    </button>
                  </div>

                  {/* Candidate Tiles */}
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }}>
                    {cluster.candidates.map((cand) => {
                      const sl = pickSliceForClusterFamily(cand, cluster.target_family_code);
                      const score = sl?.density_score.score_points ?? 0;
                      const pct = Math.max(8, Math.min(100, Math.round((score / maxScore) * 100)));
                      const isPrimary = cand.job_id === primaryJobId;
                      const demotedMap = findDemotedSiblingC1Clusters(
                        cand,
                        cluster.cluster_key,
                        queue?.amber_overlap_clusters ?? []
                      );
                      const otherFams = (cand.proposal?.proposed_slices ?? [])
                        .map((s) => s.target_family_code)
                        .filter((f) => f.toUpperCase() !== cluster.target_family_code.toUpperCase());

                      return (
                        <div
                          key={cand.job_id}
                          style={{
                            borderRadius: "12px",
                            padding: "13px 14px",
                            background: isPrimary ? "rgba(0,113,227,0.035)" : "#FBFBFD",
                            border: isPrimary ? "1px solid rgba(0,113,227,0.32)" : "1px solid rgba(0,0,0,0.08)",
                            display: "flex",
                            flexDirection: "column",
                            gap: "8px",
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                            <strong style={{ fontSize: "13px", color: "#1D1D1F", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                              {cand.original_filename}
                            </strong>
                            <div style={{ display: "flex", alignItems: "center", gap: "6px", flexShrink: 0 }}>
                              {(mode === "MODE_1_PRIMARY_AND_SUMMARY" || mode === "MODE_3_SUPERSEDE_PRIOR") && (
                                <button
                                  type="button"
                                  class={isPrimary ? "ap-btn ap-btn-primary ap-btn-sm" : "ap-btn ap-btn-ghost ap-btn-sm"}
                                  style={{ padding: "3px 8px", fontSize: "11px" }}
                                  onClick={() =>
                                    setPrimaryJobByCluster((prev) => ({ ...prev, [cluster.cluster_key]: cand.job_id }))
                                  }
                                >
                                  {isPrimary ? "Primary ✓" : "Set Primary"}
                                </button>
                              )}
                              <button
                                type="button"
                                class="ap-btn ap-btn-ghost ap-btn-sm"
                                style={{ padding: "3px 8px", fontSize: "11px" }}
                                onClick={() =>
                                  setExpandedOverlapEditorJobId((prev) => (prev === cand.job_id ? null : cand.job_id))
                                }
                              >
                                {expandedOverlapEditorJobId === cand.job_id ? "Hide Editor" : "Edit Slices"}
                              </button>
                              <button
                                type="button"
                                class="ap-btn ap-btn-ghost ap-btn-sm"
                                style={{ padding: "3px 8px", fontSize: "11px" }}
                                disabled={busyArtifactId === cand.artifact_id}
                                onClick={() => onInspectArtifactInStudio(cand.artifact_id, cand.original_filename)}
                              >
                                {busyArtifactId === cand.artifact_id ? "Opening…" : "Quick Look"}
                              </button>
                            </div>
                          </div>

                          <TriageReasoningSuperscript
                            provenance={cand.triage_provenance}
                            proposal={cand.proposal}
                            slices={overlapSlicesDraftByJob[cand.job_id] ?? cand.proposal?.proposed_slices ?? []}
                            w3cTraceId={cand.w3c_trace_id}
                          />

                          <div class="ap-tabular" style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", color: "#6E6E73" }}>
                            <span>
                              {cand.total_units} pages
                              {sl?.density_score.has_ordering_box ? " · Ordering Table ✓" : ""}
                            </span>
                            <span style={{ fontWeight: 600, color: "#1D1D1F" }}>
                              Detail {score} pts
                              <GlossarySup term="DENSITY_SCORE" />
                            </span>
                          </div>

                          <div style={{ width: "100%", height: "5px", borderRadius: "999px", background: "rgba(0,0,0,0.07)", overflow: "hidden" }}>
                            <div
                              style={{
                                width: `${pct}%`,
                                height: "100%",
                                borderRadius: "999px",
                                background: isPrimary ? "#0071E3" : "#86868B",
                              }}
                            />
                          </div>

                          {otherFams.length > 0 && (
                            <div style={{ fontSize: "11px", color: "#6E6E73" }}>
                              Also in: <strong>{Array.from(new Set(otherFams)).join(", ")}</strong>
                            </div>
                          )}

                          {demotedMap.size > 0 && (
                            <div style={{ fontSize: "11.5px", color: "#92400E", background: "#FEF3C7", padding: "6px 8px", borderRadius: "8px" }}>
                              Cross-Cluster Guard: keeps dedicated master safe in{" "}
                              {Array.from(demotedMap.entries())
                                .map(([fam, info]) => `${fam} (${info.winnerFilename})`)
                                .join(", ")}
                              .
                            </div>
                          )}

                          {mode === "MODE_2_VARIANT_PARTITION" && (
                            <input
                              type="text"
                              class="ap-input"
                              style={{ fontSize: "12px", padding: "5px 8px", background: "#FFFFFF" }}
                              value={partitionByJob[cand.job_id] ?? ""}
                              placeholder="Sub-series key (e.g. 81 / 91 / AQUA)"
                              onInput={(e) =>
                                setPartitionByJob((prev) => ({
                                  ...prev,
                                  [cand.job_id]: (e.target as HTMLInputElement).value.toUpperCase(),
                                }))
                              }
                            />
                          )}

                          {mode === "MODE_4_SEPARATE_COUSIN_FAMILY" && (
                            <input
                              type="text"
                              class="ap-input"
                              style={{ fontSize: "12px", padding: "5px 8px", background: "#FFFFFF" }}
                              value={cousinFamilyByJob[cand.job_id] ?? ""}
                              placeholder="Standalone family code"
                              onInput={(e) =>
                                setCousinFamilyByJob((prev) => ({
                                  ...prev,
                                  [cand.job_id]: (e.target as HTMLInputElement).value.toUpperCase(),
                                }))
                              }
                            />
                          )}

                          {canRatifyTriagePin && (
                            <div
                              data-testid="triage-ask-repropose-panel"
                              style={{
                                marginTop: "4px",
                                padding: "8px",
                                borderRadius: "8px",
                                background: "#FFFFFF",
                                border: "1px solid rgba(0,0,0,0.08)",
                                display: "flex",
                                flexDirection: "column",
                                gap: "6px",
                              }}
                            >
                              <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                                <input
                                  type="text"
                                  class="ap-input"
                                  style={{ flex: 1, fontSize: "11.5px", padding: "4px 8px", background: "#F8FAFC" }}
                                  value={askDraftByJob[cand.job_id] ?? ""}
                                  disabled={askBusyJobId === cand.job_id || busy}
                                  placeholder="Ask / Re-propose (e.g. Split pages 3-6 to COUSIN_FAM)"
                                  onInput={(e) =>
                                    setAskDraftByJob((prev) => ({
                                      ...prev,
                                      [cand.job_id]: (e.target as HTMLInputElement).value,
                                    }))
                                  }
                                />
                                <button
                                  type="button"
                                  class="ap-btn ap-btn-ghost ap-btn-sm"
                                  style={{ fontSize: "11px", padding: "4px 9px", whiteSpace: "nowrap" }}
                                  disabled={askBusyJobId === cand.job_id || busy}
                                  onClick={() => void handleAskOrRepropose(cand, true)}
                                >
                                  {askBusyJobId === cand.job_id ? "Thinking…" : "Ask / Re-propose"}
                                </button>
                              </div>
                              {askErrorByJob[cand.job_id] && (
                                <div style={{ fontSize: "11px", color: "#B91C1C" }}>{askErrorByJob[cand.job_id]}</div>
                              )}
                              {askResultByJob[cand.job_id] && (
                                <div style={{ fontSize: "11px", color: "#312E81", background: "#EEF2FF", padding: "5px 7px", borderRadius: "6px" }}>
                                  <strong>Unsaved draft updated</strong> — review slices and click{" "}
                                  <em>Approve &amp; Sign</em> to commit. ({askResultByJob[cand.job_id]?.answer_summary})
                                </div>
                              )}
                            </div>
                          )}

                          {expandedOverlapEditorJobId === cand.job_id && (
                            <div style={{ marginTop: "4px" }}>
                              <SliceRowEditor
                                slices={overlapSlicesDraftByJob[cand.job_id] ?? cand.proposal?.proposed_slices ?? []}
                                totalUnits={cand.total_units}
                                disabled={!canRatifyTriagePin || busy}
                                onFormatUnits={formatUnitsCompact}
                                onParseUnits={parseUnitsExpression}
                                onInferTopology={inferSliceTopologyForUnits}
                                onPatchSlice={(idx, patch) => updateOverlapSliceField(cand, idx, patch)}
                                onAddSlice={() => addOverlapSlice(cand)}
                                onRemoveSlice={(idx) => removeOverlapSlice(cand, idx)}
                                revisionToken={askRevisionByJob[cand.job_id] ?? 0}
                              />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {/* Compact 4-Way Segmented Mode Selector + Compare Details */}
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "10px" }}>
                    <div class="ap-seg">
                      {MODE_SEGMENTS.map((seg) => (
                        <button
                          key={seg.code}
                          type="button"
                          class={`ap-seg-btn${mode === seg.code ? " active" : ""}`}
                          style={{ fontSize: "12px", padding: "5px 10px" }}
                          title={seg.explain}
                          onClick={() =>
                            setSelectedModeByCluster((prev) => ({ ...prev, [cluster.cluster_key]: seg.code }))
                          }
                        >
                          {seg.short}
                        </button>
                      ))}
                    </div>

                    <details style={{ fontSize: "12px", color: "#6E6E73" }}>
                      <summary
                        style={{
                          cursor: "pointer",
                          color: "#0071E3",
                          fontWeight: 500,
                          userSelect: "none",
                          listStyle: "none",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "4px",
                        }}
                      >
                        <span class="ap-chevron">
                          <ChevronRightIcon size={12} />
                        </span>
                        <span>Compare Details</span>
                      </summary>
                      <div class="ap-tabular" style={{ marginTop: "6px", fontSize: "11.5px", color: "#424245" }}>
                        {cluster.candidates
                          .map((c) => {
                            const ds = pickSliceForClusterFamily(c, cluster.target_family_code)?.density_score;
                            return `${c.original_filename}: ${ds?.slot_count ?? 0} slots, ${ds?.total_option_token_chars ?? 0} chars, ${ds?.cad_formula_count ?? 0} CAD`;
                          })
                          .join(" · ")}
                      </div>
                    </details>
                  </div>
                </article>
              );
            })
          )}
        </div>
      )}

      {/* 3B. SPLITS & EDITS DECK (Powered by Shared Plain-English SliceRowEditor) */}
      {activeDeckTab === "singles" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          {visibleSingles.length === 0 ? (
            <div class="ap-card" style={{ padding: "24px", textAlign: "center", fontSize: "13px", color: "#6E6E73" }}>
              {singlesAll.length === 0
                ? "Zero brochure splits or typos awaiting review."
                : "No splits or edits match your search."}
            </div>
          ) : (
            visibleSingles.map((card) => {
              const draft = singleSlicesDraft[card.job_id] ?? card.proposal?.proposed_slices ?? [];
              const busy = resolvingKey === card.job_id;
              const reasons = (card.proposal?.clamp_reasons ?? []).map(humanizeClampReason);
              const bandLabel = humanizeEvidenceBand(card.proposal?.evidence_band ?? "");

              return (
                <article
                  key={card.job_id}
                  class="ap-card ap-card-amber"
                  style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "10px" }}>
                    <div>
                      <div style={{ fontSize: "11.5px", fontWeight: 600, color: "#B45309", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                        {bandLabel} · {card.total_units} pages
                      </div>
                      <h3 style={{ margin: "3px 0 0 0", fontSize: "15px", fontWeight: 600, color: "#1D1D1F" }}>
                        {card.original_filename}
                      </h3>
                      <TriageReasoningSuperscript
                        provenance={card.triage_provenance}
                        proposal={card.proposal}
                        slices={draft}
                        w3cTraceId={card.w3c_trace_id}
                      />
                      {reasons.length > 0 && (
                        <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px" }}>
                          {reasons.join(" · ")}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      disabled={!canRatifyTriagePin || busy}
                      onClick={() => void handleCommitSingleCard(card)}
                      class="ap-btn ap-btn-primary ap-btn-sm"
                    >
                      {busy ? "Saving…" : "Save & Approve"}
                    </button>
                  </div>

                  {canRatifyTriagePin && (
                    <div
                      data-testid="triage-ask-repropose-panel"
                      style={{
                        padding: "9px 11px",
                        borderRadius: "10px",
                        background: "#F8FAFC",
                        border: "1px solid rgba(0,0,0,0.08)",
                        display: "flex",
                        flexDirection: "column",
                        gap: "6px",
                      }}
                    >
                      <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                        <input
                          type="text"
                          class="ap-input"
                          style={{ flex: 1, fontSize: "12px", padding: "5px 10px", background: "#FFFFFF" }}
                          value={askDraftByJob[card.job_id] ?? ""}
                          disabled={askBusyJobId === card.job_id || busy}
                          placeholder="Ask / Re-propose split or family mapping (e.g. Separate pages 4-8 into standalone family)"
                          onInput={(e) =>
                            setAskDraftByJob((prev) => ({
                              ...prev,
                              [card.job_id]: (e.target as HTMLInputElement).value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          style={{ fontSize: "12px", padding: "5px 11px", whiteSpace: "nowrap" }}
                          disabled={askBusyJobId === card.job_id || busy}
                          onClick={() => void handleAskOrRepropose(card, false)}
                        >
                          {askBusyJobId === card.job_id ? "Thinking…" : "Ask / Re-propose"}
                        </button>
                      </div>
                      {askErrorByJob[card.job_id] && (
                        <div style={{ fontSize: "11.5px", color: "#B91C1C" }}>{askErrorByJob[card.job_id]}</div>
                      )}
                      {askResultByJob[card.job_id] && (
                        <div style={{ fontSize: "11.5px", color: "#312E81", background: "#EEF2FF", padding: "6px 9px", borderRadius: "6px" }}>
                          <strong>Unsaved draft updated</strong> — review rows below and click{" "}
                          <em>Save &amp; Approve</em> to commit. ({askResultByJob[card.job_id]?.answer_summary})
                        </div>
                      )}
                    </div>
                  )}

                  <SliceRowEditor
                    slices={draft}
                    totalUnits={card.total_units}
                    disabled={!canRatifyTriagePin || busy}
                    onFormatUnits={formatUnitsCompact}
                    onParseUnits={parseUnitsExpression}
                    onInferTopology={inferSliceTopologyForUnits}
                    onPatchSlice={(idx, patch) => updateSingleSliceField(card.job_id, idx, patch)}
                    onAddSlice={() => addSingleSlice(card.job_id, card.total_units)}
                    onRemoveSlice={(idx) => removeSingleSlice(card.job_id, idx)}
                    onQuickLook={() => onInspectArtifactInStudio(card.artifact_id, card.original_filename)}
                    revisionToken={askRevisionByJob[card.job_id] ?? 0}
                  />
                </article>
              );
            })
          )}

          {totalSinglePages > 1 && (
            <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: "10px", fontSize: "12.5px" }}>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={safeSinglePage <= 1} onClick={() => setSinglePage((p) => Math.max(1, p - 1))}>
                Prev
              </button>
              <span class="ap-tabular" style={{ color: "#6E6E73" }}>
                Page {safeSinglePage} of {totalSinglePages}
              </span>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={safeSinglePage >= totalSinglePages} onClick={() => setSinglePage((p) => Math.min(totalSinglePages, p + 1))}>
                Next
              </button>
            </div>
          )}
        </div>
      )}

      {/* 3C. READY DECK (Server-Paginated Part 2D + By Family / Flat List + Shared SliceRowEditor) */}
      {activeDeckTab === "green" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "10px", fontSize: "12px" }}>
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
              {(
                [
                  { id: "all", label: `All (${readyTotalCount})` },
                  { id: "staged", label: `Pending Publish (${pendingGreenCount})` },
                  { id: "sealed", label: `Published (${publishedGreenCount})` },
                ] as Array<{ id: ReadyStatusFilter; label: string }>
              ).map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => {
                    setReadyFilter(pill.id);
                    setReadyOffset(0);
                  }}
                  class="ap-tabular"
                  style={{
                    border: "none",
                    borderRadius: "999px",
                    padding: "4px 11px",
                    fontSize: "12px",
                    fontWeight: 600,
                    cursor: "pointer",
                    background: readyFilter === pill.id ? "#1D1D1F" : "rgba(0,0,0,0.06)",
                    color: readyFilter === pill.id ? "#FFFFFF" : "#424245",
                  }}
                >
                  {pill.label}
                </button>
              ))}
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
              <div class="ap-seg" role="group" aria-label="Ready list grouping">
                <button
                  type="button"
                  class={`ap-seg-btn${readyGroupMode === "family" ? " active" : ""}`}
                  style={{ fontSize: "11.5px", padding: "4px 9px" }}
                  onClick={() => {
                    setReadyGroupMode("family");
                    setReadyOffset(0);
                  }}
                >
                  By Family
                </button>
                <button
                  type="button"
                  class={`ap-seg-btn${readyGroupMode === "flat" ? " active" : ""}`}
                  style={{ fontSize: "11.5px", padding: "4px 9px" }}
                  onClick={() => {
                    setReadyGroupMode("flat");
                    setReadyOffset(0);
                  }}
                >
                  Flat List
                </button>
              </div>
              <span class="ap-tabular" style={{ color: "#6E6E73" }}>
                {readyLoading
                  ? "Loading…"
                  : `Showing ${readyItems.length} of ${readyFilteredCount} brochures`}
              </span>
            </div>
          </div>

          {readyItems.length === 0 ? (
            <div class="ap-card" style={{ padding: "24px", textAlign: "center", fontSize: "13px", color: "#6E6E73" }}>
              {readyLoading ? "Loading brochures…" : "No ready brochures match this filter."}
            </div>
          ) : (() => {
            const renderReadyRow = (g: TriageQueueItemCardDto, rowIdx: number) => {
              const isSealed = g.job_status === "COMMITTED_REGIME_1";
              const isEditing = editingGreenJobId === g.job_id;
              const busyGreen = resolvingKey === g.job_id;
              const sliceSummary =
                g.committed_slices.length > 0
                  ? g.committed_slices
                      .map(
                        (s) =>
                          `${s.target_family_code} · ${humanizeSliceRoleShort(s.slice_role)} · pp. ${formatUnitsCompact(s.unit_indices)}`
                      )
                      .join("  |  ")
                  : "Verified single-family brochure";

              return (
                <div
                  key={g.job_id}
                  style={{ borderTop: rowIdx === 0 ? "none" : "1px solid rgba(0,0,0,0.06)" }}
                >
                  <div class="ap-list-row" style={{ borderTop: "none" }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontSize: "13.5px", fontWeight: 500, color: "#1D1D1F", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {g.original_filename}{" "}
                        <span class="ap-tabular" style={{ color: "#86868B", fontWeight: 400, fontSize: "12px" }}>
                          · {g.total_units}p
                        </span>
                      </div>
                      <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {sliceSummary}
                      </div>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexShrink: 0 }}>
                      <span
                        style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: "12px", fontWeight: 600, color: isSealed ? "#0071E3" : "#16A34A" }}
                        title={g.resolved_triage_pin_id ? `Ed25519 Pin ${g.resolved_triage_pin_id}` : "Auto-staged"}
                      >
                        <span class={`ap-dot ${isSealed ? "ap-dot-blue" : "ap-dot-green"}`} style={{ width: "6px", height: "6px" }} />
                        {isSealed ? "Published" : "Ready"}
                      </span>

                      {!isSealed && canRatifyTriagePin && (
                        <button
                          type="button"
                          data-testid="edit-ready-slices-btn"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          onClick={() => openGreenSliceEditor(g)}
                        >
                          {isEditing ? "Close" : "Edit"}
                        </button>
                      )}

                      <button
                        type="button"
                        class="ap-btn ap-btn-ghost ap-btn-sm"
                        disabled={busyArtifactId === g.artifact_id}
                        onClick={() => onInspectArtifactInStudio(g.artifact_id, g.original_filename)}
                      >
                        {busyArtifactId === g.artifact_id ? "Opening…" : "Quick Look"}
                      </button>
                    </div>
                  </div>

                  {isEditing && !isSealed && (
                    <div style={{ padding: "0 16px 16px 16px", background: "#FBFBFD" }}>
                      <div style={{ paddingTop: "12px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", flexDirection: "column", gap: "10px" }}>
                        <SliceRowEditor
                          slices={greenSlicesDraft[g.job_id] ?? []}
                          totalUnits={g.total_units}
                          disabled={busyGreen}
                          onFormatUnits={formatUnitsCompact}
                          onParseUnits={parseUnitsExpression}
                          onInferTopology={inferSliceTopologyForUnits}
                          onPatchSlice={(idx, patch) => updateGreenSliceField(g.job_id, idx, patch)}
                          onAddSlice={() => addGreenSlice(g.job_id, g.total_units)}
                          onRemoveSlice={(idx) => removeGreenSlice(g.job_id, idx)}
                        />
                        <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
                          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setEditingGreenJobId(null)}>
                            Cancel
                          </button>
                          <button
                            type="button"
                            class="ap-btn ap-btn-green ap-btn-sm"
                            disabled={busyGreen}
                            onClick={() => void handleSaveEditedGreenCard(g)}
                          >
                            {busyGreen ? "Saving…" : "Save Changes"}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              );
            };

            if (readyGroupMode === "family") {
              const grouped = new Map<string, TriageQueueItemCardDto[]>();
              for (const g of readyItems) {
                const fam = g.committed_slices[0]?.target_family_code || "UNASSIGNED";
                const bucket = grouped.get(fam);
                if (bucket) {
                  bucket.push(g);
                } else {
                  grouped.set(fam, [g]);
                }
              }
              return (
                <div data-testid="ready-brochures-list" style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                  {Array.from(grouped.entries()).map(([famCode, famItems]) => {
                    const isCollapsed = Boolean(collapsedFamilies[famCode]);
                    return (
                      <div key={famCode} class="ap-list">
                        <button
                          type="button"
                          onClick={() =>
                            setCollapsedFamilies((prev) => ({ ...prev, [famCode]: !prev[famCode] }))
                          }
                          style={{
                            width: "100%",
                            padding: "10px 16px",
                            background: "#FBFBFD",
                            border: "none",
                            borderBottom: isCollapsed ? "none" : "1px solid rgba(0,0,0,0.06)",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            cursor: "pointer",
                            textAlign: "left",
                          }}
                        >
                          <span style={{ display: "inline-flex", alignItems: "center", gap: "7px", fontSize: "13px", fontWeight: 600, color: "#1D1D1F" }}>
                            <span class={`ap-chevron${isCollapsed ? "" : " open"}`} style={{ color: "#6E6E73" }}>
                              <ChevronRightIcon size={13} />
                            </span>
                            <span>{famCode}</span>
                          </span>
                          <span class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73", fontWeight: 500 }}>
                            {famItems.length} brochure{famItems.length === 1 ? "" : "s"}
                          </span>
                        </button>
                        {!isCollapsed && famItems.map((g, rowIdx) => renderReadyRow(g, rowIdx))}
                      </div>
                    );
                  })}
                </div>
              );
            }

            return (
              <div class="ap-list" data-testid="ready-brochures-list">
                {readyItems.map((g, rowIdx) => renderReadyRow(g, rowIdx))}
              </div>
            );
          })()}

          {totalGreenPages > 1 && (
            <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: "10px", fontSize: "12.5px" }}>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={readyOffset <= 0 || readyLoading}
                onClick={() => setReadyOffset((o) => Math.max(0, o - READY_PAGE_SIZE))}
              >
                Prev
              </button>
              <span class="ap-tabular" style={{ color: "#6E6E73" }}>
                Page {readyCurrentPage} of {totalGreenPages}
              </span>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={!readyPageSnap?.has_more || readyLoading}
                onClick={() => setReadyOffset((o) => o + READY_PAGE_SIZE)}
              >
                Next
              </button>
            </div>
          )}
        </div>
      )}

      {/* 4. APPLE CONFIRMATION SHEET FOR PUBLISH CATALOG */}
      {showPublishSheet && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="publish-sheet-title"
          class="ap-sheet-backdrop"
          data-testid="publish-confirmation-sheet"
          onClick={() => setShowPublishSheet(false)}
        >
          <div class="ap-confirm-sheet" onClick={(e) => e.stopPropagation()}>
            <h2 id="publish-sheet-title" style={{ margin: 0, fontSize: "17px", fontWeight: 600, color: "#1D1D1F" }}>
              Publish Catalog Cohort?
            </h2>
            <p style={{ margin: "8px 0 16px 0", fontSize: "13px", color: "#6E6E73", lineHeight: 1.55 }}>
              Seals <strong style={{ color: "#1D1D1F" }}>{stagedReady} verified brochure(s)</strong> across{" "}
              <strong style={{ color: "#1D1D1F" }}>{barrierStatus?.unratified_batch_ids.length ?? 1} batch(es)</strong>{" "}
              with an immutable <strong style={{ color: "#1D1D1F" }}>Ed25519</strong> Steward signature and queues
              compact compiler receipts (₹0 idle until compilation runs).
            </p>
            <label style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "12px", fontWeight: 500, color: "#424245" }}>
              Steward Note (optional)
              <input
                type="text"
                class="ap-input"
                value={stewardSealNote}
                placeholder="e.g. Verified catalog baseline cohort"
                onInput={(e) => setStewardSealNote((e.target as HTMLInputElement).value)}
              />
            </label>
            <div style={{ marginTop: "20px", display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button
                type="button"
                class="ap-btn ap-btn-ghost"
                disabled={sealingCohort}
                onClick={() => setShowPublishSheet(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                data-testid="confirm-publish-ed25519-btn"
                class="ap-btn ap-btn-green"
                disabled={sealingCohort}
                onClick={() => void handleRatifyCohortBarrier()}
              >
                {sealingCohort ? "Signing…" : "Sign & Publish (Ed25519)"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

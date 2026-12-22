/**
 * Props-Pure Horizontal 5-Stage Progressive Stepper Header (`StudioStageStepperHeader.tsx` — `FR-09A`).
 * Strictly props-pure (`<= 220 LOC`, `0` `api/` imports, `0` raw `fetch`, `0` Web Storage).
 */
import type { ComponentChildren } from "preact";
import { AlertIcon, CheckCircleIcon, HelpIcon, LockIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type {
  CatalogStudioStageReadinessDto,
  EpochReleaseOverviewDto,
  RollingBuildWorkspaceSummaryDto,
} from "../../../types/api";

export type StudioStageNumber = 1 | 2 | 3 | 4 | 5;

export interface StudioStageStepperHeaderProps {
  readonly activeStage: StudioStageNumber;
  readonly onSelectStage: (stage: StudioStageNumber) => void;
  readonly workspace: RollingBuildWorkspaceSummaryDto | null;
  readonly stageReadiness: CatalogStudioStageReadinessDto | null;
  readonly releaseOverview: EpochReleaseOverviewDto | null;
  readonly canSafetyApprove: boolean;
  readonly postSealEpochCode: string | null;
  readonly rollingBuildBadge?: ComponentChildren;
  readonly onOpenGlossary: () => void;
  readonly onNavigateToLookup: () => void;
  readonly onNavigateToUat: () => void;
  readonly onNavigateToControlPlaneSafety: () => void;
}

const STAGES: ReadonlyArray<{ id: StudioStageNumber; title: string }> = [
  { id: 1, title: "1. Foundation Setup" },
  { id: 2, title: "2. Compile & Inspect" },
  { id: 3, title: "3. Resolve & Curate" },
  { id: 4, title: "4. Verify & Seal" },
  { id: 5, title: "5. Live Ops & Evolution" },
];

export function StudioStageStepperHeader(props: StudioStageStepperHeaderProps) {
  const {
    activeStage,
    onSelectStage,
    workspace,
    stageReadiness,
    releaseOverview,
    canSafetyApprove,
    postSealEpochCode,
    rollingBuildBadge,
    onOpenGlossary,
    onNavigateToLookup,
    onNavigateToUat,
    onNavigateToControlPlaneSafety,
  } = props;

  const activeEpochCode = releaseOverview?.active_epoch?.epoch_code ?? workspace?.active_epoch_code ?? null;
  const stage5Locked = activeEpochCode === null;
  const compiledCount = workspace?.compiled_family_count ?? 0;
  const committedSlices = workspace?.committed_cohort_slice_count ?? 0;
  const stage1Complete = Boolean(stageReadiness?.vertical_pack_bound && stageReadiness?.all_packs_ratified);
  const redCount = stageReadiness?.safety_red_queue_count ?? workspace?.open_red_conflict_count ?? 0;
  const openBlockers = redCount + (stageReadiness?.steward_amber_queue_count ?? 0);

  function badgeFor(stage: StudioStageNumber): { label: string; bg: string; fg: string } {
    if (stage === 1) {
      if (stage1Complete) return { label: "Complete", bg: "#E8F8EE", fg: "#15803D" };
      return stageReadiness?.vertical_pack_bound
        ? { label: "Action Needed (1)", bg: "#FEF3C7", fg: "#B45309" }
        : { label: "Pending", bg: "#F5F5F7", fg: "#6E6E73" };
    }
    if (stage === 2) {
      if (compiledCount > 0) return { label: `Ready (${compiledCount})`, bg: "#E8F8EE", fg: "#15803D" };
      return committedSlices > 0
        ? { label: `Action Needed (${committedSlices})`, bg: "#FEF3C7", fg: "#B45309" }
        : { label: "Pending", bg: "#F5F5F7", fg: "#6E6E73" };
    }
    if (stage === 3) {
      if (compiledCount === 0) return { label: "Pending", bg: "#F5F5F7", fg: "#6E6E73" };
      return openBlockers > 0
        ? { label: `Action Needed (${openBlockers})`, bg: "#FEE2E2", fg: "#B91C1C" }
        : { label: "Complete", bg: "#E8F8EE", fg: "#15803D" };
    }
    if (stage === 4) {
      if (activeEpochCode) return { label: "Complete", bg: "#E8F8EE", fg: "#15803D" };
      return compiledCount > 0 && openBlockers === 0 && stage1Complete
        ? { label: "Ready", bg: "#EBF5FF", fg: "#0071E3" }
        : { label: "Pending", bg: "#F5F5F7", fg: "#6E6E73" };
    }
    return stage5Locked
      ? { label: "Locked until Epoch E0", bg: "#F5F5F7", fg: "#86868B" }
      : { label: `Live (${activeEpochCode})`, bg: "#E8F8EE", fg: "#15803D" };
  }

  const softPrereqMissing =
    (activeStage === 2 && !stage1Complete) || ((activeStage === 3 || activeStage === 4) && compiledCount === 0);

  return (
    <section class="ap-card" style={{ padding: "18px 22px" }} data-testid="studio-stage-stepper-header">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "12px" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <h1 style={{ margin: 0, fontSize: "20px", fontWeight: 600, letterSpacing: "-0.02em" }}>
              Catalog Studio [5B]
            </h1>
            <GlossarySup term="SWAPPABLE_SLICE_PORT" />
          </div>
          <div
            data-testid="downstream-readiness-funnel"
            style={{ marginTop: "6px", fontSize: "12.5px", color: "#424245", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}
          >
            <span>5A Brochures: <strong>{committedSlices}</strong></span>
            <span>→</span>
            <span>Compiled Families: <strong>{compiledCount}</strong></span>
            <span>→</span>
            <span>Open Blockers: <strong style={{ color: openBlockers > 0 ? "#B91C1C" : "#15803D" }}>{openBlockers}</strong></span>
            <span>→</span>
            <span>Live Epoch: <code style={{ fontFamily: "var(--ap-mono)" }}>{activeEpochCode ?? "Awaiting E0"}</code></span>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          {rollingBuildBadge}
          {canSafetyApprove && stage5Locked && (
            <button type="button" class="ap-btn ap-btn-danger-ghost ap-btn-sm" data-testid="pre-e0-pause-compilation-link" onClick={onNavigateToControlPlaneSafety}>
              Pause Compilation (Control Plane)
            </button>
          )}
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onOpenGlossary}>
            <HelpIcon size={13} />
            <span>Glossary</span>
          </button>
        </div>
      </div>

      <nav
        aria-label="Catalog Studio 5-Stage Progression"
        data-testid="studio-stage-stepper"
        style={{ marginTop: "14px", paddingTop: "12px", borderTop: "1px solid rgba(0,0,0,0.06)", display: "flex", gap: "8px", flexWrap: "wrap" }}
      >
        {STAGES.map((st) => {
          const badge = badgeFor(st.id);
          const locked = st.id === 5 && stage5Locked;
          const active = activeStage === st.id;
          return (
            <button
              key={st.id}
              type="button"
              data-testid={`studio-stage-tab-${st.id}`}
              disabled={locked}
              title={locked ? "Seal Epoch E0 in Stage 4 to unlock Live Ops & Evolution" : st.title}
              onClick={() => onSelectStage(st.id)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                padding: "7px 12px",
                borderRadius: "10px",
                border: active ? "1.5px solid #0071E3" : "1px solid rgba(0,0,0,0.10)",
                background: active ? "#EBF5FF" : locked ? "#F9FAFB" : "#FFFFFF",
                color: locked ? "#86868B" : "#1D1D1F",
                fontSize: "12.5px",
                fontWeight: active ? 600 : 500,
                cursor: locked ? "not-allowed" : "pointer",
              }}
            >
              {locked && <LockIcon size={12} />}
              <span>{st.title}</span>
              <span data-testid={`studio-stage-badge-${st.id}`} style={{ fontSize: "10.5px", fontWeight: 600, padding: "2px 7px", borderRadius: "999px", background: badge.bg, color: badge.fg }}>
                {badge.label}
              </span>
            </button>
          );
        })}
      </nav>

      {softPrereqMissing && (
        <div
          data-testid="stage-soft-prereq-banner"
          style={{ marginTop: "10px", padding: "8px 12px", borderRadius: "8px", background: "#FFFDF5", border: "1px solid #FDE68A", color: "#92400E", fontSize: "12px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
            <AlertIcon size={13} />
            <span>
              {activeStage === 2
                ? "Read-Only Peek: Bind & ratify standards in Stage 1 before compiling."
                : "Read-Only Peek: Compile >= 1 family in Stage 2 before resolving or verifying."}
            </span>
          </span>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="goto-prereq-stage-btn" onClick={() => onSelectStage(activeStage === 2 ? 1 : 2)}>
            {activeStage === 2 ? "Go to Stage 1" : "Go to Stage 2"}
          </button>
        </div>
      )}

      {postSealEpochCode && (
        <div
          data-testid="post-seal-verification-cta"
          style={{ marginTop: "10px", padding: "10px 14px", borderRadius: "10px", background: "#E8F8EE", border: "1px solid #BBF7D0", color: "#15803D", fontSize: "12.5px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}
        >
          <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontWeight: 600 }}>
            <CheckCircleIcon size={14} />
            <span>Epoch {postSealEpochCode} sealed and promoted to live catalog!</span>
          </span>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" data-testid="verify-in-lookup-5c-btn" onClick={onNavigateToLookup}>
              Verify in Product Lookup [5C]
            </button>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" data-testid="run-uat-screen3-btn" onClick={onNavigateToUat}>
              Run UAT [3]
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

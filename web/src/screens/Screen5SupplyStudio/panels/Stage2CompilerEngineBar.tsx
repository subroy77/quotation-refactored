/**
 * Stage 2 Compiler & 6-Agent Guild Control Bar (`FR-09C-01`, `FR-09C-03`).
 *
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML.
 * Displays Fast Table Compile, live DB-backed S0..S4 checkpoint telemetry,
 * Needs Attention filter chip, and per-family Guild reanalysis CTA.
 */

import type { ComponentChildren } from "preact";
import type {
  GuildStageStepTelemetryDto,
  GuildStudioOverviewDto,
  RollingBuildWorkspaceSummaryDto,
} from "../../../types/api";

export interface Stage2CompilerEngineBarProps {
  readonly workspace: RollingBuildWorkspaceSummaryDto | null;
  readonly guildOverview: GuildStudioOverviewDto | null;
  readonly canRunCompiler: boolean;
  readonly runningCompiler: boolean;
  readonly reanalyzingFamily: boolean;
  readonly selectedFamilyCode: string | null;
  readonly needsAttentionCount: number;
  readonly needsAttentionFilter: boolean;
  readonly compileActions?: ComponentChildren;
  readonly onToggleNeedsAttentionFilter: () => void;
  readonly onRunCompiler: (forceReextract: boolean) => void;
  readonly onBackfillGuild: () => void;
  readonly onReanalyzeSelectedFamily: () => void;
}

const STEP_SHORT_NAMES: Record<string, string> = {
  S0_SIEVE: "S0 Sieve",
  S1_VISION_2A_2B: "S1 Vision",
  S2_GRAMMAR_AGENT_3: "S2 Grammar",
  S3_COMPILER_AGENT_4: "S3 CEGAR",
  S4_CRITIC_AGENT_5: "S4 Critic",
};

function stepTone(status: GuildStageStepTelemetryDto["status"]): {
  bg: string;
  fg: string;
  border: string;
} {
  switch (status) {
    case "VERIFIED":
      return { bg: "#E8F8EE", fg: "#15803D", border: "rgba(21,128,61,0.22)" };
    case "RUNNING":
      return { bg: "#EEF2FF", fg: "#4338CA", border: "rgba(79,70,229,0.25)" };
    case "QUEUED":
      return { bg: "#EBF5FF", fg: "#005BBF", border: "rgba(0,91,191,0.22)" };
    case "BLOCKED":
      return { bg: "#FEE2E2", fg: "#B91C1C", border: "rgba(185,28,28,0.25)" };
    default:
      return { bg: "#F5F5F7", fg: "#6E6E73", border: "rgba(0,0,0,0.08)" };
  }
}

export function Stage2CompilerEngineBar(props: Stage2CompilerEngineBarProps) {
  const {
    workspace,
    guildOverview,
    canRunCompiler,
    runningCompiler,
    reanalyzingFamily,
    selectedFamilyCode,
    needsAttentionCount,
    needsAttentionFilter,
    compileActions,
    onToggleNeedsAttentionFilter,
    onRunCompiler,
    onBackfillGuild,
    onReanalyzeSelectedFamily,
  } = props;

  const telemetry = guildOverview?.stage_telemetry ?? [
    { step_code: "S0_SIEVE", status: "IDLE" as const, completed_slices: 0, active_slices: 0, failed_slices: 0 },
    { step_code: "S1_VISION_2A_2B", status: "IDLE" as const, completed_slices: 0, active_slices: 0, failed_slices: 0 },
    { step_code: "S2_GRAMMAR_AGENT_3", status: "IDLE" as const, completed_slices: 0, active_slices: 0, failed_slices: 0 },
    { step_code: "S3_COMPILER_AGENT_4", status: "IDLE" as const, completed_slices: 0, active_slices: 0, failed_slices: 0 },
    { step_code: "S4_CRITIC_AGENT_5", status: "IDLE" as const, completed_slices: 0, active_slices: 0, failed_slices: 0 },
  ];

  const hasCompiled = (workspace?.compiled_family_count ?? 0) > 0;

  return (
    <section
      class="ap-card"
      data-testid="stage2-compiler-engine-bar"
      style={{
        padding: "14px 18px",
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
          gap: "10px",
        }}
      >
        <div>
          <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
            Compiler &amp; 6-Agent Guild Engine
          </strong>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            {hasCompiled
              ? `${workspace?.compiled_family_count ?? 0} compiled families · ${workspace?.gate_g2_verified_count ?? 0} Gate G2 verified · Build ${workspace?.build_state ?? "READY"}`
              : "No compiled slices yet — run Fast Table Compile from Stage 5A triaged pages (zero synthetic defaults)."}
          </div>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          <button
            type="button"
            class={needsAttentionFilter ? "ap-btn ap-btn-primary ap-btn-sm" : "ap-btn ap-btn-ghost ap-btn-sm"}
            data-testid="needs-attention-filter-btn"
            onClick={onToggleNeedsAttentionFilter}
          >
            Needs Attention ({needsAttentionCount})
          </button>

          {compileActions ?? (
            <>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="run-compiler-fast-btn"
                disabled={!canRunCompiler || runningCompiler}
                onClick={() => onRunCompiler(false)}
              >
                {runningCompiler ? "Compiling…" : "Fast Table Compile (₹0 LLM)"}
              </button>

              <button
                type="button"
                class="ap-btn ap-btn-secondary ap-btn-sm"
                data-testid="run-compiler-reextract-btn"
                disabled={!canRunCompiler || runningCompiler}
                onClick={() => onRunCompiler(true)}
              >
                Rebuild Slices
              </button>
            </>
          )}

          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            data-testid="guild-backfill-btn"
            disabled={!canRunCompiler || runningCompiler}
            onClick={onBackfillGuild}
          >
            Backfill Guild Into Build
          </button>

          {selectedFamilyCode && (
            <button
              type="button"
              class="ap-btn ap-btn-secondary ap-btn-sm"
              data-testid="reanalyze-selected-family-btn"
              disabled={!canRunCompiler || reanalyzingFamily}
              onClick={onReanalyzeSelectedFamily}
            >
              {reanalyzingFamily ? `Re-Analyzing ${selectedFamilyCode}…` : `Re-Analyze ${selectedFamilyCode} w/ Guild`}
            </button>
          )}
        </div>
      </div>

      {/* Live S0..S4 Telemetry Pills from PostgreSQL Checkpoints */}
      <div
        data-testid="guild-live-telemetry-strip"
        style={{
          display: "flex",
          gap: "8px",
          flexWrap: "wrap",
          alignItems: "center",
          paddingTop: "6px",
          borderTop: "1px solid rgba(0,0,0,0.06)",
        }}
      >
        <span style={{ fontSize: "11px", fontWeight: 600, color: "#6E6E73" }}>
          Guild Pipeline:
        </span>
        {telemetry.map((st) => {
          const tone = stepTone(st.status);
          return (
            <span
              key={st.step_code}
              data-testid={`guild-step-pill-${st.step_code}`}
              style={{
                padding: "3px 10px",
                borderRadius: "999px",
                fontSize: "11px",
                fontWeight: 600,
                background: tone.bg,
                color: tone.fg,
                border: `1px solid ${tone.border}`,
              }}
            >
              {STEP_SHORT_NAMES[st.step_code] ?? st.step_code} · {st.status}
              {st.completed_slices > 0 ? ` (${st.completed_slices})` : ""}
            </span>
          );
        })}
      </div>
    </section>
  );
}

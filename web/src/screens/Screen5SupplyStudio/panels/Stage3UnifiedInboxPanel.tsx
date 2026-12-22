/**
 * Unified Stage 3 Action Inbox (`FR-09D-01`, `FR-09D-02`):
 * `🔴 Safety Sign-Offs` | `🟡 Diagnostics & Gaps` | `🔵 Steward Curation`
 *
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 * Includes selectable pending Family Safety Envelope Co-Sign rows (proposer != signer),
 * blocking gap cards w/ `✦` Guild superscripts, and popup step-up CTA (0 raw `≤ 900s OIDC auth`).
 */

import { GlossarySup } from "../../../components/GlossaryTerm";
import { ReasoningSuperscript } from "../../../components/ReasoningSuperscript";
import type {
  CompiledFamilyExplorerCardDto,
  CompilerDiagnosticProposalDto,
  FamilyGuildTraceSummaryDto,
  GuildStudioOverviewDto,
  PrecedentInboxOverviewDto,
  SupplyStudioGovernanceOverviewDto,
} from "../../../types/api";
import { CompilerDiagnosticsInboxPanel } from "./CompilerDiagnosticsInboxPanel";

export interface Stage3UnifiedInboxPanelProps {
  readonly compiledFamilies: readonly CompiledFamilyExplorerCardDto[];
  readonly governanceOverview: SupplyStudioGovernanceOverviewDto | null;
  readonly guildOverview: GuildStudioOverviewDto | null;
  readonly diagnostics: readonly CompilerDiagnosticProposalDto[];
  readonly precedentOverview: PrecedentInboxOverviewDto | null;
  readonly loadingDiagnostics: boolean;
  readonly acceptingProposalId: string | null;
  readonly isStepUpStale: boolean;
  readonly canCurate: boolean;
  readonly canSafetyApprove: boolean;
  readonly currentPrincipalOid?: string | null;
  readonly pendingHydrotestCount?: number;
  readonly pendingPackProposalCount?: number;
  readonly openRedConflictCount?: number;
  readonly onGoToStage1?: () => void;
  readonly onGoToStage2: () => void;
  readonly onOpenRulesFormulasSkills: () => void;
  readonly onOpenCopilot: () => void;
  readonly onTriggerStepUpReauth: () => void;
  readonly onCosignSafetyEnvelope: (familyCode: string) => void;
  readonly onCountersignOverlay: (overlayId: string) => void;
  readonly onCountersignEpochProposal: (expectedSha256: string) => void;
  readonly onRefreshDiagnostics: () => void;
  readonly onAcceptDiagnostic: (params: {
    proposalId: string;
    expectedFamilyEpoch: number;
    rationale: string;
    humanWitnessConfirmed: boolean;
  }) => void;
  readonly onPromoteNomination: (nominationId: string, targetScope: string, partnerCode: string | null) => void;
  readonly onAskSteer?: (familyCode: string, contextHint: string) => void;
  readonly onJumpToBbox?: (target: {
    artifactId: string;
    pageNumber: number;
    normBbox: [number, number, number, number];
    label: string;
  }) => void;
}

export function Stage3UnifiedInboxPanel(props: Stage3UnifiedInboxPanelProps) {
  const {
    compiledFamilies,
    governanceOverview,
    guildOverview,
    diagnostics,
    precedentOverview,
    loadingDiagnostics,
    acceptingProposalId,
    isStepUpStale,
    canCurate,
    canSafetyApprove,
    currentPrincipalOid,
    pendingHydrotestCount = 0,
    pendingPackProposalCount = 0,
    openRedConflictCount = 0,
    onGoToStage1,
    onGoToStage2,
    onOpenRulesFormulasSkills,
    onOpenCopilot,
    onTriggerStepUpReauth,
    onCosignSafetyEnvelope,
    onCountersignOverlay,
    onCountersignEpochProposal,
    onRefreshDiagnostics,
    onAcceptDiagnostic,
    onPromoteNomination,
    onAskSteer,
    onJumpToBbox,
  } = props;

  if (compiledFamilies.length === 0) {
    return (
      <section class="ap-card" style={{ padding: "28px 24px", textAlign: "center" }} data-testid="stage3-empty-compile-gate">
        <h3 style={{ margin: "0 0 8px 0", fontSize: "16px", fontWeight: 600 }}>
          Stage 3 Resolution Queue Requires Compiled Families
        </h3>
        <p style={{ margin: "0 auto 14px auto", maxWidth: "520px", fontSize: "13px", color: "#6E6E73" }}>
          Compile at least one product family in Stage 2 before resolving safety sign-offs, diagnostics, or authoring rules and formulas.
        </p>
        <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onGoToStage2}>
          Go to Stage 2 (Compile &amp; Explore)
        </button>
      </section>
    );
  }

  const approvedSet = new Set(
    (guildOverview?.safety_envelope_approvals ?? [])
      .map((a) => String(a.family_code ?? "").toUpperCase())
      .filter(Boolean)
  );
  const pendingEnvelopes = compiledFamilies.filter((f) => !approvedSet.has(f.family_code.toUpperCase()));
  const pendingOverlays = governanceOverview?.pending_safety_overlays ?? [];
  const blockingGaps = (precedentOverview?.brochure_gap_tickets ?? []).filter(
    (g) => g.resolution_disposition === "OPEN_INSPECT_BROCHURE"
  );
  const openNominations = governanceOverview?.open_field_nominations ?? [];
  const openFeedback = governanceOverview?.open_feedback_notes ?? [];
  const traceByFamily = new Map<string, FamilyGuildTraceSummaryDto>(
    (guildOverview?.family_traces ?? []).map((t) => [t.family_code.toUpperCase(), t])
  );

  const safetyCount =
    pendingEnvelopes.length +
    pendingOverlays.length +
    (governanceOverview?.pending_epoch_proposal ? 1 : 0) +
    pendingHydrotestCount +
    pendingPackProposalCount +
    openRedConflictCount;
  const diagnosticsGapCount = diagnostics.filter((d) => d.status === "OPEN").length + blockingGaps.length;
  const curationCount = openNominations.length + openFeedback.length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }} data-testid="stage3-unified-inbox-panel">
      {/* Top Stage 3 Action Bar */}
      <section class="ap-card" style={{ padding: "16px 20px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>
            Stage 3 · Unified Resolution &amp; Authoring Inbox
          </h2>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px", display: "flex", gap: "12px", flexWrap: "wrap" }}>
            <span>🔴 Safety Sign-Offs: <strong>{safetyCount}</strong></span>
            <span>🟡 Diagnostics &amp; Gaps: <strong>{diagnosticsGapCount}</strong></span>
            <span>🔵 Steward Curation: <strong>{curationCount}</strong></span>
          </div>
        </div>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            class="ap-btn ap-btn-primary ap-btn-sm"
            data-testid="open-rules-formulas-skills-btn"
            disabled={!canCurate}
            onClick={onOpenRulesFormulasSkills}
          >
            + Rules, Formulas &amp; Skills
          </button>
          <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" onClick={onOpenCopilot}>
            Ask Supply Copilot
          </button>
        </div>
      </section>

      {/* Lane 1: Red Safety Sign-Offs */}
      <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="stage3-lane-safety-signoffs">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#B91C1C" }}>
            🔴 Safety Sign-Offs ({safetyCount})
          </h3>
          {isStepUpStale && (
            <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" data-testid="stage3-stepup-reauth-btn" onClick={onTriggerStepUpReauth}>
              Sign In to Enable Approval (Popup)
            </button>
          )}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {governanceOverview?.pending_epoch_proposal && (
            <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid #FCA5A5", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap", fontSize: "12.5px" }}>
              <div>
                <strong>Pending Epoch Seal Proposal</strong> · Proposed by {governanceOverview.pending_epoch_proposal.proposer_display_name}
                {currentPrincipalOid === governanceOverview.pending_epoch_proposal.proposer_entra_oid && " · ⛔ Switch to a distinct Safety Approver"}
              </div>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={!canSafetyApprove || currentPrincipalOid === governanceOverview.pending_epoch_proposal.proposer_entra_oid}
                onClick={() =>
                  isStepUpStale
                    ? onTriggerStepUpReauth()
                    : onCountersignEpochProposal(governanceOverview.pending_epoch_proposal!.candidate_state_sha256)
                }
              >
                {isStepUpStale ? "Sign In & Countersign" : "Countersign & Seal Epoch"}
              </button>
            </div>
          )}

          {pendingEnvelopes.map((fam) => {
            const isSelfProposer = Boolean(
              currentPrincipalOid && fam.proposer_entra_oid && fam.proposer_entra_oid === currentPrincipalOid
            );
            return (
              <div
                key={`${fam.family_code}:${fam.variant_partition_key}`}
                data-testid={`safety-envelope-row-${fam.family_code}`}
                style={{ padding: "10px 12px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid #FECACA", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap", fontSize: "12.5px" }}
              >
                <div>
                  <strong>{fam.family_code}</strong> · {fam.display_title} · Envelope Co-Sign
                  {isSelfProposer && " (⛔ You proposed this build — requires peer Safety Approver)"}
                </div>
                <button
                  type="button"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  data-testid={`cosign-envelope-btn-${fam.family_code}`}
                  disabled={!canSafetyApprove || isSelfProposer}
                  onClick={() => (isStepUpStale ? onTriggerStepUpReauth() : onCosignSafetyEnvelope(fam.family_code))}
                >
                  {isStepUpStale ? "Sign In & Co-Sign" : "Co-Sign Safety Envelope"}
                </button>
              </div>
            );
          })}

          {pendingOverlays.map((ov) => {
            const isSelf = Boolean(currentPrincipalOid && currentPrincipalOid === ov.proposer_entra_oid);
            return (
              <div key={ov.overlay_id} style={{ padding: "10px 12px", borderRadius: "10px", background: "#FEF2F2", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap", fontSize: "12.5px" }}>
                <div>
                  <strong>{ov.family_code}</strong> · {ov.sentence_pill?.consequent_note_or_token ?? ov.overlay_id}
                  {isSelf && " (⛔ Distinct peer Safety Approver required)"}
                </div>
                <button
                  type="button"
                  class="ap-btn ap-btn-primary ap-btn-sm"
                  disabled={!canSafetyApprove || isSelf}
                  onClick={() => (isStepUpStale ? onTriggerStepUpReauth() : onCountersignOverlay(ov.overlay_id))}
                >
                  {isStepUpStale ? "Sign In & Activate" : "Countersign & Activate"}
                </button>
              </div>
            );
          })}

          {safetyCount === 0 && (
            <div style={{ fontSize: "12.5px", color: "#15803D", fontWeight: 500 }}>
              ✓ All Safety Sign-Offs clear.
            </div>
          )}

          {(pendingHydrotestCount > 0 || pendingPackProposalCount > 0 || openRedConflictCount > 0) && (
            <div
              data-testid="stage3-stage1-safety-summary"
              style={{
                padding: "10px 12px",
                borderRadius: "10px",
                background: "#FEF2F2",
                border: "1px solid #FECACA",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "10px",
                flexWrap: "wrap",
                fontSize: "12px",
              }}
            >
              <div>
                <strong>Pending Safety Items in Stage 1 / Stage 2:</strong>{" "}
                {pendingPackProposalCount > 0 && `${pendingPackProposalCount} Stratum-β pack approval(s) · `}
                {pendingHydrotestCount > 0 && `${pendingHydrotestCount} hydrotest MAWP divisor(s) · `}
                {openRedConflictCount > 0 && `${openRedConflictCount} RED safety conflict(s)`}
              </div>
              <div style={{ display: "flex", gap: "6px" }}>
                {onGoToStage1 && (pendingPackProposalCount > 0 || pendingHydrotestCount > 0) && (
                  <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" onClick={onGoToStage1}>
                    Review in Stage 1
                  </button>
                )}
                {openRedConflictCount > 0 && (
                  <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" onClick={onGoToStage2}>
                    Inspect RED Conflicts
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Lane 2: Yellow Diagnostics & Brochure Gaps */}
      <section class="ap-card" style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: "10px" }} data-testid="stage3-lane-diagnostics-gaps">
        <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#B45309" }}>
          🟡 Diagnostics &amp; Brochure Gaps ({diagnosticsGapCount})
        </h3>

        <CompilerDiagnosticsInboxPanel
          proposals={diagnostics}
          isLoading={loadingDiagnostics}
          acceptingProposalId={acceptingProposalId}
          familyTraces={guildOverview?.family_traces}
          onRefresh={onRefreshDiagnostics}
          onAcceptProposal={onAcceptDiagnostic}
          onAskSteer={onAskSteer}
          onJumpToBbox={onJumpToBbox}
        />

        {blockingGaps.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
            {blockingGaps.map((gap) => (
              <div key={gap.gap_ticket_id} style={{ padding: "10px 12px", borderRadius: "10px", background: "#FFFBEB", border: "1px solid #FDE68A", fontSize: "12px" }}>
                <strong>{gap.inferred_family_code}</strong> · {gap.unmatched_historical_model_code}: Missing{" "}
                <code>{gap.missing_token_or_pattern}</code>
                <ReasoningSuperscript
                  familyCode={gap.inferred_family_code}
                  trace={traceByFamily.get(gap.inferred_family_code.toUpperCase()) ?? null}
                  summaryText={`${gap.unmatched_historical_model_code}: ${gap.missing_token_or_pattern}`}
                  onAskSteer={onAskSteer}
                />
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Lane 3: Blue Steward Curation & Check C9/FG-09 */}
      <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="stage3-lane-steward-curation">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#005BBF" }}>
            🔵 Steward Curation ({curationCount})
          </h3>
          {governanceOverview && (
            <div style={{ fontSize: "12px", color: "#6E6E73" }}>
              Legacy &amp; Spare Closure <GlossarySup term="STATIC_LINKER_C1_C8" />:{" "}
              <strong style={{ color: governanceOverview.check_c9_passed ? "#15803D" : "#B91C1C" }}>
                {governanceOverview.check_c9_passed ? "PASS" : "BLOCKED"}
              </strong>{" "}
              · Zero Prototype Seed Refs:{" "}
              <strong style={{ color: governanceOverview.fg09_seed_retirement_passed ? "#15803D" : "#B91C1C" }}>
                {governanceOverview.fg09_seed_retirement_passed ? "PASS" : "VIOLATION"}
              </strong>
            </div>
          )}
        </div>

        {curationCount === 0 ? (
          <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
            No pending EPC field nominations or reference feedback notes.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {openNominations.map((nom) => (
              <div key={nom.nomination_id} style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", fontSize: "12px" }}>
                <div>
                  <strong>{nom.family_code}</strong> · {nom.sanitized_trigger_summary} ({nom.distinct_won_po_count} Won PO)
                </div>
                <div style={{ display: "flex", gap: "6px" }}>
                  <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" disabled={!canCurate} onClick={() => onPromoteNomination(nom.nomination_id, "CONSULTANT_SPEC_STANDARD", nom.partner_code ?? "EIL")}>
                    Promote Consultant ({nom.partner_code ?? "EIL"})
                  </button>
                  <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={!canCurate} onClick={() => onPromoteNomination(nom.nomination_id, "GLOBAL_TENANT_CATALOG", null)}>
                    Promote Global
                  </button>
                </div>
              </div>
            ))}
            {openFeedback.map((fb) => (
              <div key={fb.feedback_note_id} style={{ padding: "8px 12px", borderRadius: "8px", background: "#F5F5F7", fontSize: "12px" }}>
                <strong>{fb.family_code}</strong> ({fb.feedback_kind}): {fb.note_summary} — {fb.submitted_by_display}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

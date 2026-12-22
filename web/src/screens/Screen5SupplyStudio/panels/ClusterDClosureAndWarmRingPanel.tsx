/**
 * Props-Pure Cluster-D Verification, Causal Canary, 20-Probe Crucible, Steward Formula/Skill Builder &
 * N=3 Warm-Ring Rollback Panel (`Screen 5B View 3` — `Q-SS-29..40` / `UX-04` #77).
 *
 * Receives callbacks and typed DTOs strictly via props (zero direct network imports, zero browser storage).
 */

import type {
  RegisterFormulaExpressionPayloadDto,
  SupplyClosureOverviewDto,
  UpsertSkillPlaybookPayloadDto,
} from "../../../types/api";

export type ClusterDSectionFilter = "ALL" | "CRUCIBLE_ONLY" | "CANARY_ONLY" | "WARM_RING_ONLY";

export interface ClusterDClosureAndWarmRingPanelProps {
  overview: SupplyClosureOverviewDto | null;
  canStewardRollback: boolean;
  canSafetyEmergencyBrake: boolean;
  canCurateFormulasAndSkills?: boolean;
  availableFamilyCodes?: readonly string[];
  currentPrincipalOid?: string | null;
  sectionFilter?: ClusterDSectionFilter;
  onWarmRollback: (
    targetEpochId: string,
    emergencyBrake: boolean,
    lane2Action?: "AUTO" | "STAGE_PROPOSAL" | "COUNTERSIGN_AND_ROLLBACK"
  ) => Promise<void>;
  onRegisterFormula?: (payload: RegisterFormulaExpressionPayloadDto) => Promise<void>;
  onUpsertSkillPlaybook?: (payload: UpsertSkillPlaybookPayloadDto) => Promise<void>;
}

export function ClusterDClosureAndWarmRingPanel(props: ClusterDClosureAndWarmRingPanelProps) {
  const {
    overview,
    canStewardRollback,
    canSafetyEmergencyBrake,
    currentPrincipalOid,
    sectionFilter = "ALL",
    onWarmRollback,
  } = props;

  if (!overview) {
    return null;
  }

  const canary = overview.canary_causal_receipt;
  const healthyMount = overview.mount_health.state === "MOUNT_VERIFIED_HEALTHY";
  const showWarmRing = sectionFilter === "ALL" || sectionFilter === "WARM_RING_ONLY";
  const showCanary = sectionFilter === "ALL" || sectionFilter === "CANARY_ONLY";
  const showCrucible = sectionFilter === "ALL" || sectionFilter === "CRUCIBLE_ONLY";
  const showBandB = sectionFilter === "ALL";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }} data-testid="cluster-d-closure-view3-panel">
      {/* 1. N = 3 Warm-Partition Ring & < 50 ms Monotonic Rollback Bar (Q-SS-31 / Q-SS-32) */}
      {showWarmRing && (
      <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="warm-ring-rollback-bar">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "12px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600 }}>
              N = 3 Warm-Partition Ring &amp; &lt; 50 ms Monotonic Rollback Bar
            </h2>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Two-Link Mount Seal:{" "}
              <strong style={{ color: healthyMount ? "#15803D" : "#B91C1C" }}>{overview.mount_health.state}</strong>{" "}
              (Quote HTTP {overview.mount_health.quote_plane_http_status} · Recovery HTTP{" "}
              {overview.mount_health.recovery_plane_http_status}) · Check C10 Market Lenses:{" "}
              <strong style={{ color: overview.check_c10_market_lens_closure.passed ? "#15803D" : "#B91C1C" }}>
                {overview.check_c10_market_lens_closure.passed ? "PASS" : "BLOCKED"}
              </strong>
            </div>
          </div>
        </div>

        {overview.pending_rollback_proposal && (
          <div
            data-testid="pending-lane2-rollback-proposal-banner"
            style={{
              marginBottom: "12px",
              padding: "10px 12px",
              borderRadius: "10px",
              background: "#FEF2F2",
              border: "1px solid #FCA5A5",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "10px",
              fontSize: "12.5px",
            }}
          >
            <div>
              <strong>Pending Lane-2 Safety-Tightening Rollback:</strong>{" "}
              <code>{overview.pending_rollback_proposal.target_epoch_id}</code> · Proposed by{" "}
              <strong>{overview.pending_rollback_proposal.proposer_display_name}</strong>
              {currentPrincipalOid === overview.pending_rollback_proposal.proposer_entra_oid
                ? " (⛔ Proposer == You — switch to distinct Safety Approver)"
                : " (Awaiting second Safety Approver confirmation via popup sign-in)"}
            </div>
            <button
              type="button"
              class="ap-btn ap-btn-primary ap-btn-sm"
              disabled={
                !canSafetyEmergencyBrake ||
                currentPrincipalOid === overview.pending_rollback_proposal.proposer_entra_oid
              }
              onClick={() =>
                void onWarmRollback(
                  overview.pending_rollback_proposal!.target_epoch_id,
                  false,
                  "COUNTERSIGN_AND_ROLLBACK"
                )
              }
            >
              Countersign &amp; Execute Rollback
            </button>
          </div>
        )}

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "10px" }}>
          {(overview.warm_ring ?? []).map((bank) => (
            <div
              key={bank.cartridge_epoch_id}
              style={{
                padding: "12px 14px",
                borderRadius: "10px",
                background: bank.is_active ? "#E8F8EE" : "#F5F5F7",
                border: `1px solid ${bank.is_active ? "#86EFAC" : "rgba(0,0,0,0.08)"}`,
                fontSize: "12px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong>{bank.cartridge_epoch_id}</strong>
                <code>seq={bank.activation_seq}</code>
              </div>
              <div style={{ color: "#6E6E73", marginTop: "4px" }}>
                Attached: {String(bank.partition_attached)} · Open Draft Refs: {bank.open_quote_draft_refcount}
                {bank.has_active_safety_recall ? " · 🔴 SAFETY RECALLED" : ""}
              </div>
              {!bank.is_active && bank.partition_attached && (
                <div style={{ marginTop: "8px", display: "flex", gap: "6px", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    data-testid={`warm-rollback-btn-${bank.cartridge_epoch_id}`}
                    disabled={!canStewardRollback || bank.has_active_safety_recall}
                    onClick={() => void onWarmRollback(bank.cartridge_epoch_id, false)}
                  >
                    ⏪ &lt; 50 ms Warm Rollback
                  </button>
                  {canSafetyEmergencyBrake && !bank.has_active_safety_recall && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                      onClick={() => void onWarmRollback(bank.cartridge_epoch_id, true)}
                    >
                      Lane 3 Brake
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
      )}

      {/* 2. Causal 3-Bucket Canary Attribution Card (Q-SS-29) */}
      {showCanary && (
      <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="canary-causal-three-bucket-card">
        <h2 style={{ margin: "0 0 8px 0", fontSize: "15.5px", fontWeight: 600 }}>
          Causal 3-Bucket Canary Attribution (Semantic Equivalence Φ(y) &amp; Narrow τ_m(x))
        </h2>
        {!canary.candidate_epoch_sha256 && (
          <div style={{ fontSize: "12px", color: "#6E6E73", marginBottom: "8px" }}>
            Awaiting airlocked <code>canary-eval-job</code> receipt (0 synthetic holdout seeds loaded).
          </div>
        )}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "10px", fontSize: "12.5px" }}>
          <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
            <div style={{ color: "#6E6E73", fontSize: "11.5px" }}>Bucket 1 · Benign Equivalent</div>
            <strong style={{ fontSize: "16px" }}>{canary.dev55_benign_equivalent_count} DEV_55</strong>
          </div>
          <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#EBF5FF", color: "#1E3A8A" }}>
            <div style={{ fontSize: "11.5px" }}>Bucket 2 · Explained Intentional</div>
            <strong style={{ fontSize: "16px" }}>
              {canary.dev55_explained_count} DEV_55 / {canary.holdout30_explained_count} Holdout
            </strong>
          </div>
          <div
            style={{
              padding: "10px 12px",
              borderRadius: "10px",
              background:
                canary.dev55_unexplained_regression_count + canary.holdout30_unexplained_regression_count === 0
                  ? "#E8F8EE"
                  : "#FEF2F2",
              color:
                canary.dev55_unexplained_regression_count + canary.holdout30_unexplained_regression_count === 0
                  ? "#15803D"
                  : "#B91C1C",
            }}
          >
            <div style={{ fontSize: "11.5px" }}>Bucket 3 · Unexplained Regressions</div>
            <strong style={{ fontSize: "16px" }}>
              {canary.dev55_unexplained_regression_count + canary.holdout30_unexplained_regression_count} (Safety:{" "}
              {canary.holdout30_safety_violation_count})
            </strong>
          </div>
          <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
            <div style={{ color: "#6E6E73", fontSize: "11.5px" }}>Masked Holdout Raw Δ</div>
            <strong style={{ fontSize: "16px" }}>{canary.holdout30_raw_score_delta_bps} bps</strong>
          </div>
        </div>
      </section>
      )}

      {/* 3. Zero-History 20-Probe Synthetic Crucible & 3 Sample Probe Cards (Q-SS-33) */}
      {showCrucible && (
      <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="zero-history-crucible-card">
        <h2 style={{ margin: "0 0 8px 0", fontSize: "15.5px", fontWeight: 600 }}>
          &lt; 3-History 20-Probe Synthetic Crucible &amp; ISA-20 Dry-Render Gate
        </h2>
        {(overview.zero_history_crucibles ?? []).map((sc) => (
          <div key={sc.family_code} style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            <div style={{ fontSize: "12.5px" }}>
              <strong>{sc.family_code}</strong> ({sc.precedent_case_count} precedents) · Disposition:{" "}
              <code style={{ fontWeight: 700 }}>{sc.disposition}</code> · S1={sc.s1_nominal_passed}/5 · S2=
              {sc.s2_boundary_passed}/5 · S3={sc.s3_safety_veto_passed}/5 · S4={sc.s4_humility_abstain_passed}/5 ·
              ISA-20={sc.isa20_dry_render_passed}/20 ·{" "}
              <code>synthetic_self_generated={String(sc.synthetic_self_generated)}</code>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "8px" }}>
              {(sc.sample_cards ?? []).map((card) => (
                <div
                  key={card.probe_id}
                  style={{ padding: "10px 12px", borderRadius: "8px", background: "#F5F5F7", fontSize: "11.5px" }}
                >
                  <div>
                    <strong>{card.probe_id}</strong> · <code>{card.stratum}</code>
                  </div>
                  <div style={{ color: "#424245", marginTop: "3px" }}>{card.synthetic_buyer_prompt}</div>
                  <div style={{ color: card.passed ? "#15803D" : "#B91C1C", fontWeight: 600, marginTop: "4px" }}>
                    {card.actual_outcome_code}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </section>
      )}

      {/* 4. 10-Domain Band-B Policy Plane, Q-SS-39 θ_skills & Q-SS-40 Formula DSL Summary */}
      {showBandB && (overview.band_b_policy_plane || overview.skill_playbooks_c11 || overview.verified_formulas) && (
        <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="final-sweep-policy-skills-formulas-card">
          <div style={{ marginBottom: "10px" }}>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600 }}>
              Multi-Tenant Policy Plane · Q-SS-39 Hoare θ_skills (Check C11) · Q-SS-40 Verified Decimal Formula DSL
            </h2>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "10px", fontSize: "12px" }}>
            {overview.band_b_policy_plane && (
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                <div style={{ color: "#6E6E73", fontSize: "11px" }}>Band-B Policy Plane (Q-SS-38 § 6)</div>
                <strong>{overview.band_b_policy_plane.domain_count} / 16 Domains Sealed</strong>
                <div style={{ marginTop: "3px", fontFamily: "var(--ap-mono)", fontSize: "11px" }}>
                  leaf={(overview.band_b_policy_plane.leaf_policy_sha256 ?? "").slice(0, 16)}…
                </div>
              </div>
            )}
            {overview.skill_playbooks_c11 && (
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: overview.skill_playbooks_c11.passed ? "#E8F8EE" : "#FEF2F2" }}>
                <div style={{ color: "#6E6E73", fontSize: "11px" }}>Q-SS-39 Hoare Skill Linker (Check C11)</div>
                <strong>
                  {overview.skill_playbooks_c11.verified_playbook_count} Playbooks ·{" "}
                  {overview.skill_playbooks_c11.c5_skill_subtyping_closed ? "C11 PASS" : "BLOCKED"}
                </strong>
                <div style={{ marginTop: "3px", fontSize: "11px" }}>
                  {overview.skill_playbooks_c11.total_reference_slice_count} REFERENCES/*.md slices
                </div>
              </div>
            )}
            {overview.verified_formulas && (
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#EBF5FF" }}>
                <div style={{ color: "#1E3A8A", fontSize: "11px" }}>Q-SS-40 Pure-Decimal Formula DSL</div>
                <strong style={{ color: "#1E3A8A" }}>
                  {overview.verified_formulas.length} Verified Formula(s) · 0 dynamic eval
                </strong>
                <div style={{ marginTop: "3px", fontSize: "11px", color: "#1E3A8A" }}>
                  3rd-Order PR Handoffs: {overview.operator_synthesis_handoffs?.length ?? 0}
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

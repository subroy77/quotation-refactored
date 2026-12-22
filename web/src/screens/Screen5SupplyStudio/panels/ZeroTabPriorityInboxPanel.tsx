/**
 * Props-Pure `View 1: Priority Action Inbox` (`ZeroTabPriorityInboxPanel.tsx` — `Q-SS-25 / Q-SS-27 / Q-SS-28`).
 *
 * Splits cleanly into:
 * - `🔴 Safety Queue` (`SAFETY_APPROVER` Pending Lane-2 Co-Signatures w/ `Proposer != You` guard)
 * - `🟡 Steward Queue` (`K >= 3` EPC/Project Field Nominations, Catalog Feedback Notes, & Legacy/Spare Cross-Over `Check C9`)
 * - Calm green Zero-Inbox Healthy banner when `0` blockers remain.
 * Strictly props-pure (`CA-09.5` panel contract).
 */

import type { SupplyStudioGovernanceOverviewDto } from "../../../types/api";

export interface ZeroTabPriorityInboxPanelProps {
  overview: SupplyStudioGovernanceOverviewDto | null;
  canCurate: boolean;
  canSafetyApprove: boolean;
  currentPrincipalOid?: string | null;
  onOpenRuleStudio: () => void;
  onCountersignOverlay: (overlayId: string) => Promise<void>;
  onCountersignEpochProposal?: (expectedSha256: string) => Promise<void>;
  onPromoteNomination: (nominationId: string, targetScope: string, partnerCode: string | null) => Promise<void>;
}

export function ZeroTabPriorityInboxPanel(props: ZeroTabPriorityInboxPanelProps) {
  const {
    overview,
    canCurate,
    canSafetyApprove,
    currentPrincipalOid,
    onOpenRuleStudio,
    onCountersignOverlay,
    onCountersignEpochProposal,
    onPromoteNomination,
  } = props;

  if (!overview) {
    return (
      <section class="ap-card" style={{ padding: "18px 20px", fontSize: "13px", color: "#6E6E73" }}>
        Loading Priority Action Inbox…
      </section>
    );
  }

  const pendingSafetyOverlays = overview.pending_safety_overlays ?? [];
  const openFieldNominations = overview.open_field_nominations ?? [];
  const openFeedbackNotes = overview.open_feedback_notes ?? [];
  const partnerProfiles = overview.partner_profiles ?? [];
  const legacyTransducers = overview.legacy_transducers ?? [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }} data-testid="zero-tab-priority-inbox-panel">
      {/* Top Action Strip */}
      <section class="ap-card" style={{ padding: "16px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>
              View 1 · Priority Action Inbox (Zero-Tab 3-Lane Triage)
            </h2>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Check C9 Legacy &amp; Spare Closure:{" "}
              <strong style={{ color: overview.check_c9_passed ? "#15803D" : "#B91C1C" }}>
                {overview.check_c9_passed ? "PASS" : "BLOCKED"}
              </strong>{" "}
              · FG-09 Zero Prototype Seed Refs:{" "}
              <strong style={{ color: overview.fg09_seed_retirement_passed ? "#15803D" : "#B91C1C" }}>
                {overview.fg09_seed_retirement_passed ? "PASS" : "VIOLATION"}
              </strong>
            </div>
          </div>

          <button
            type="button"
            data-testid="open-rule-studio-drawer-btn"
            class="ap-btn ap-btn-primary ap-btn-sm"
            disabled={!canCurate}
            onClick={onOpenRuleStudio}
          >
            + Author Sentence-Pill Rule
          </button>
        </div>

        {overview.zero_inbox_healthy && (
          <div
            data-testid="zero-inbox-calm-green-banner"
            style={{
              marginTop: "12px",
              padding: "12px 14px",
              borderRadius: "10px",
              background: "#E8F8EE",
              color: "#15803D",
              fontSize: "13px",
              fontWeight: 500,
            }}
          >
            ✓ Zero-Inbox Healthy — 0 pending Lane-2 safety co-signatures, 0 unreviewed field nominations, and 0 open feedback notes.
          </div>
        )}
      </section>

      {/* Red Safety Queue */}
      {(pendingSafetyOverlays.length > 0 || Boolean(overview.pending_epoch_proposal)) && (
        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="safety-lane2-inbox-queue">
          <h3 style={{ margin: "0 0 10px 0", fontSize: "14.5px", fontWeight: 600, color: "#B91C1C" }}>
            🔴 Safety Queue · Pending Lane-2 Distinct-Identity Co-Signatures ({overview.safety_red_queue_count})
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {overview.pending_epoch_proposal && (
              <div
                data-testid="pending-lane2-epoch-proposal-card"
                style={{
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
                  <strong>Pending Lane-2 Epoch Seal Proposal</strong> · Digest{" "}
                  <code>{(overview.pending_epoch_proposal.candidate_state_sha256 ?? "").slice(0, 12)}…</code>
                  <div style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                    Proposed by <strong>{overview.pending_epoch_proposal.proposer_display_name}</strong> (
                    <code>{(overview.pending_epoch_proposal.proposer_entra_oid ?? "").slice(0, 12)}…</code>)
                    {currentPrincipalOid === overview.pending_epoch_proposal.proposer_entra_oid
                      ? " · ⛔ Self-countersign blocked (switch to distinct Safety Approver)"
                      : " · Ready for distinct Safety Approver confirmation (popup sign-in)"}
                  </div>
                </div>
                {onCountersignEpochProposal && (
                  <button
                    type="button"
                    data-testid="countersign-lane2-epoch-proposal-btn"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    disabled={
                      !canSafetyApprove ||
                      currentPrincipalOid === overview.pending_epoch_proposal.proposer_entra_oid
                    }
                    onClick={() =>
                      void onCountersignEpochProposal(
                        overview.pending_epoch_proposal!.candidate_state_sha256
                      )
                    }
                  >
                    Countersign &amp; Seal Epoch
                  </button>
                )}
              </div>
            )}
            {pendingSafetyOverlays.map((ov) => {
              const isSelfProposer = Boolean(
                currentPrincipalOid && currentPrincipalOid === ov.proposer_entra_oid
              );
              return (
                <div
                  key={ov.overlay_id}
                  style={{
                    padding: "10px 12px",
                    borderRadius: "10px",
                    background: "#FEF2F2",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "10px",
                    fontSize: "12.5px",
                  }}
                >
                  <div>
                    <strong>{ov.family_code}</strong> · <code>{ov.sentence_pill?.intent_kind}</code> —{" "}
                    {ov.sentence_pill?.consequent_note_or_token}
                    <div style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                      Proposer OID: <code>{(ov.proposer_entra_oid ?? "").slice(0, 12)}…</code>{" "}
                      {isSelfProposer
                        ? "(⛔ Proposer == You — switch to distinct Safety Approver)"
                        : "(Requires distinct Safety Approver & popup sign-in confirmation)"}
                    </div>
                  </div>
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    disabled={!canSafetyApprove || isSelfProposer}
                    onClick={() => void onCountersignOverlay(ov.overlay_id)}
                  >
                    Ed25519 Countersign &amp; Activate
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Amber Steward Queue: Field Nominations & Feedback Notes */}
      {(openFieldNominations.length > 0 || openFeedbackNotes.length > 0) && (
        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="steward-amber-inbox-queue">
          <h3 style={{ margin: "0 0 10px 0", fontSize: "14.5px", fontWeight: 600, color: "#B45309" }}>
            🟡 Steward Queue · EPC Field Nominations &amp; Reference Desk Feedback ({overview.steward_amber_queue_count})
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {openFieldNominations.map((nom) => (
              <div
                key={nom.nomination_id}
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: "#FFFDF5",
                  border: "1px solid #FDE68A",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "10px",
                  fontSize: "12.5px",
                }}
              >
                <div>
                  <strong>{nom.family_code}</strong> · {nom.sanitized_trigger_summary}
                  <div style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                    Origin: <code>{nom.trigger_origin}</code> · {nom.distinct_project_count} settled project(s) ·{" "}
                    {nom.distinct_engineer_count} engineer(s) · {nom.distinct_won_po_count} Won PO
                    {nom.short_window_burst_warning ? " · ⚠️ < 14d Burst Warning" : ""}
                  </div>
                </div>
                <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    disabled={!canCurate}
                    onClick={() =>
                      void onPromoteNomination(
                        nom.nomination_id,
                        "CONSULTANT_SPEC_STANDARD",
                        nom.partner_code ?? "EIL"
                      )
                    }
                  >
                    Promote to Consultant Profile ({nom.partner_code ?? "EIL"})
                  </button>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={!canCurate}
                    onClick={() => void onPromoteNomination(nom.nomination_id, "GLOBAL_TENANT_CATALOG", null)}
                  >
                    Promote Global
                  </button>
                </div>
              </div>
            ))}

            {openFeedbackNotes.map((fb) => (
              <div
                key={fb.feedback_note_id}
                style={{ padding: "9px 12px", borderRadius: "8px", background: "#F5F5F7", fontSize: "12px" }}
              >
                🚩 <strong>{fb.family_code}</strong> ({fb.feedback_kind}): {fb.note_summary} — by{" "}
                <em>{fb.submitted_by_display}</em>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* EPC Partner Profiles & Asymmetric Legacy Transducer Atlas Summary */}
      <section class="ap-card" style={{ padding: "16px 20px" }}>
        <h3 style={{ margin: "0 0 8px 0", fontSize: "14px", fontWeight: 600 }}>
          Active EPC Partner Profiles ({partnerProfiles.length}) &amp; Legacy / Consumable Spare Transducers ({legacyTransducers.length})
        </h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px", fontSize: "12px" }}>
          {partnerProfiles.map((p) => (
            <div key={p.partner_profile_id} style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
              <strong>{p.canonical_partner_code}</strong> · {p.partner_display_name}
              <div style={{ color: "#6E6E73", marginTop: "4px" }}>
                Overrides:{" "}
                {Object.entries(p.slot_preference_overrides ?? {})
                  .map(([k, v]) => `${k}=${v}`)
                  .join(", ")}
              </div>
            </div>
          ))}
          {legacyTransducers.map((lt) => (
            <div
              key={`${lt.legacy_family_prefix}:${lt.legacy_token_code ?? "ROOT"}`}
              style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}
            >
              <strong>
                {lt.legacy_family_prefix}
                {lt.legacy_token_code ? ` · ${lt.legacy_token_code}` : ""}
              </strong>{" "}
              → <code>{lt.target_modern_family_code ?? "ABSTAIN"}</code>
              <div style={{ color: "#6E6E73", marginTop: "4px" }}>{lt.fitment_delta_warning_note}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

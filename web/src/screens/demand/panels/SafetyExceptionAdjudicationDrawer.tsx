/**
 * Leaf Panel #7 — DEV-55 Native 2-Touch Safety Exception Overlay Adjudication Drawer
 * (`web/src/screens/demand/panels/SafetyExceptionAdjudicationDrawer.tsx`).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Enforces `DEV_55`-only scope via Native 2-Touch Proposals (Touch-1 Propose -> Touch-2 Peer Adjudicate;
 * zero raw RS256 JWT paste boxes).
 */

import { useState } from "preact/hooks";
import type {
  Dev55SafetyExceptionOverlayDto,
  SafetyExceptionClass,
} from "../../../types/demandGlassbox";
import { findWall1CurrencyViolation } from "../../../types/demandGlassbox";

export interface PendingDev55ProposalView {
  readonly proposal_id: string;
  readonly case_id: string;
  readonly item_tag_or_slot_key: string;
  readonly exception_class: SafetyExceptionClass;
  readonly status: string;
  readonly proposer_oid: string;
  readonly proposer_display_name: string;
}

export interface SafetyExceptionAdjudicationDrawerProps {
  readonly overlays: readonly Dev55SafetyExceptionOverlayDto[];
  readonly pendingProposals?: readonly PendingDev55ProposalView[];
  readonly overlayBundleSha256: string;
  readonly currentActorOid: string;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly busy: boolean;
  readonly onRequestStepUpReauth: () => void;
  readonly onProposeOverlay: (draft: {
    readonly caseId: string;
    readonly itemTagOrSlotKey: string;
    readonly exceptionClass: SafetyExceptionClass;
    readonly historicalOfferDefectSummary: string;
    readonly expectedSafeSystemVerdict: string;
    readonly buyerClauseEvidenceSha256: string;
    readonly buyerClauseEvidenceBlobUri?: string | null;
    readonly supersedesOverlayId: string | null;
  }) => void;
  readonly onAdjudicateProposal?: (
    proposalId: string,
    decision: "RATIFY_ACTIVE" | "REJECT"
  ) => void;
}

const EXCEPTION_CLASSES: readonly SafetyExceptionClass[] = [
  "SILENT_EX_DOWNGRADE_VETO",
  "LAWFUL_IS_BARRIER_WP_EXEMPTION",
  "FLUID_PHASE_MISMATCH_VETO",
  "NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS",
  "CROSS_SHEET_SG_OR_TAG_DROP",
  "SILENT_TEMP_OR_RANGE_DERATING",
  "SILENT_WETTED_MOC_SUBSTITUTION",
  "QUANTITY_OR_SIZE_COLLAPSE",
  "LEGAL_KYC_TAX_OR_WARRANTY_DRIFT",
  "TOXIC_CORRUPT_DATASHEET_ANOMALY",
];

export function SafetyExceptionAdjudicationDrawer(props: SafetyExceptionAdjudicationDrawerProps) {
  const {
    overlays,
    pendingProposals = [],
    overlayBundleSha256,
    currentActorOid,
    stepUpAuthAgeSeconds,
    busy,
    onRequestStepUpReauth,
    onProposeOverlay,
    onAdjudicateProposal,
  } = props;

  const [caseId, setCaseId] = useState<string>("");
  const [itemTagOrSlotKey, setItemTagOrSlotKey] = useState<string>("");
  const [exceptionClass, setExceptionClass] = useState<SafetyExceptionClass>(
    "SILENT_EX_DOWNGRADE_VETO"
  );
  const [defectSummary, setDefectSummary] = useState<string>("");
  const [expectedVerdict, setExpectedVerdict] = useState<string>("");
  const [evidenceSha256, setEvidenceSha256] = useState<string>("");
  const [evidenceBlobUri, setEvidenceBlobUri] = useState<string>("");
  const [supersedesId, setSupersedesId] = useState<string>("");
  const [formError, setFormError] = useState<string | null>(null);

  const stepUpFresh = stepUpAuthAgeSeconds !== null && stepUpAuthAgeSeconds <= 900;

  function handleSubmit(): void {
    const cleanCase = caseId.trim();
    const cleanSlot = itemTagOrSlotKey.trim();
    const cleanDefect = defectSummary.trim();
    const cleanVerdict = expectedVerdict.trim();
    const cleanSha = evidenceSha256.trim().toLowerCase();
    const cleanUri = evidenceBlobUri.trim();

    if (!cleanCase || !cleanSlot) {
      setFormError("DEV_55 case_id and item_tag_or_slot_key are required.");
      return;
    }
    if (cleanDefect.length < 8 || cleanVerdict.length < 8) {
      setFormError("Defect summary and expected safe verdict must be at least 8 characters.");
      return;
    }
    if (!/^[0-9a-f]{64}$/.test(cleanSha)) {
      setFormError("Buyer clause evidence SHA-256 must be 64 lowercase hex characters.");
      return;
    }
    if (cleanUri && cleanUri.includes("eval-blind-holdout-vault")) {
      setFormError("Wall 5 Airlock: blind holdout vault URIs are strictly forbidden.");
      return;
    }
    const leak = findWall1CurrencyViolation(`${cleanDefect} ${cleanVerdict}`);
    if (leak) {
      setFormError(`Wall 1 blocked currency/pricing token "${leak}" in overlay text.`);
      return;
    }
    setFormError(null);
    onProposeOverlay({
      caseId: cleanCase,
      itemTagOrSlotKey: cleanSlot,
      exceptionClass,
      historicalOfferDefectSummary: cleanDefect,
      expectedSafeSystemVerdict: cleanVerdict,
      buyerClauseEvidenceSha256: cleanSha,
      buyerClauseEvidenceBlobUri: cleanUri || null,
      supersedesOverlayId: supersedesId.trim() || null,
    });
  }

  return (
    <section
      class="ap-card"
      data-testid="safety-exception-adjudication-drawer"
      style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            DEV-55 Safety Exception Overlay Adjudication ({overlays.length})
          </h3>
          <div style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
            Bundle SHA-256: <code>{overlayBundleSha256 ? `${overlayBundleSha256.slice(0, 16)}…` : "empty"}</code> · Actor OID:{" "}
            <code>{currentActorOid.slice(0, 10)}…</code> (Native 2-Touch Step-Up &le; 900s)
          </div>
        </div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={busy}
          onClick={onRequestStepUpReauth}
        >
          {stepUpFresh ? `Step-Up Fresh (${stepUpAuthAgeSeconds}s)` : "Refresh Step-Up Auth"}
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "8px" }}>
        <input
          type="text"
          class="ap-input"
          placeholder="DEV_55 case_id"
          value={caseId}
          disabled={busy}
          onInput={(e) => setCaseId((e.target as HTMLInputElement).value)}
        />
        <input
          type="text"
          class="ap-input"
          placeholder="Item tag or slot key"
          value={itemTagOrSlotKey}
          disabled={busy}
          onInput={(e) => setItemTagOrSlotKey((e.target as HTMLInputElement).value)}
        />
        <select
          aria-label="Safety exception class"
          class="ap-select"
          value={exceptionClass}
          disabled={busy}
          onChange={(e) =>
            setExceptionClass((e.target as HTMLSelectElement).value as SafetyExceptionClass)
          }
        >
          {EXCEPTION_CLASSES.map((ec) => (
            <option key={ec} value={ec}>
              {ec}
            </option>
          ))}
        </select>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "8px" }}>
        <input
          type="text"
          class="ap-input"
          placeholder="Historical offer defect summary (>= 8 chars)"
          value={defectSummary}
          disabled={busy}
          onInput={(e) => setDefectSummary((e.target as HTMLInputElement).value)}
        />
        <input
          type="text"
          class="ap-input"
          placeholder="Expected safe system verdict (>= 8 chars)"
          value={expectedVerdict}
          disabled={busy}
          onInput={(e) => setExpectedVerdict((e.target as HTMLInputElement).value)}
        />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "8px" }}>
        <input
          type="text"
          class="ap-input"
          placeholder="Buyer clause evidence SHA-256 (64-hex)"
          value={evidenceSha256}
          disabled={busy}
          onInput={(e) => setEvidenceSha256((e.target as HTMLInputElement).value)}
        />
        <input
          type="text"
          class="ap-input"
          placeholder="Evidence blob:// URI (optional)"
          value={evidenceBlobUri}
          disabled={busy}
          onInput={(e) => setEvidenceBlobUri((e.target as HTMLInputElement).value)}
        />
        <input
          type="text"
          class="ap-input"
          placeholder="Supersedes overlay UUID (optional)"
          value={supersedesId}
          disabled={busy}
          onInput={(e) => setSupersedesId((e.target as HTMLInputElement).value)}
        />
      </div>

      {formError && (
        <div role="alert" style={{ fontSize: "12px", color: "#D70015", fontWeight: 600 }}>
          {formError}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
          Touch-1 records your signed proposal; a distinct Safety Approver countersigns in Touch-2.
        </span>
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy}
          onClick={handleSubmit}
        >
          {busy ? "Submitting Proposal…" : "Propose DEV-55 Overlay (2-Touch)"}
        </button>
      </div>

      {pendingProposals.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          <strong style={{ fontSize: "12px", color: "#1D1D1F" }}>
            Pending Peer Adjudication ({pendingProposals.length})
          </strong>
          {pendingProposals.map((prop) => {
            const isSelf = prop.proposer_oid === currentActorOid;
            return (
              <div
                key={prop.proposal_id}
                style={{
                  padding: "9px 11px",
                  borderRadius: "9px",
                  background: "#FFFBEB",
                  border: "1px solid #FDE68A",
                  fontSize: "12px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "8px",
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong>{prop.case_id}</strong> · <code>{prop.item_tag_or_slot_key}</code> ·{" "}
                  <code>{prop.exception_class}</code> · Proposed by {prop.proposer_display_name}
                </div>
                {isSelf ? (
                  <span style={{ fontSize: "11px", color: "#B45309", fontWeight: 600 }}>
                    Awaiting Distinct Peer
                  </span>
                ) : (
                  onAdjudicateProposal && (
                    <div style={{ display: "flex", gap: "6px" }}>
                      <button
                        type="button"
                        class="ap-btn ap-btn-primary ap-btn-sm"
                        disabled={busy || !stepUpFresh}
                        onClick={() => onAdjudicateProposal(prop.proposal_id, "RATIFY_ACTIVE")}
                      >
                        Peer Ratify
                      </button>
                      <button
                        type="button"
                        class="ap-btn ap-btn-ghost ap-btn-sm"
                        disabled={busy}
                        onClick={() => onAdjudicateProposal(prop.proposal_id, "REJECT")}
                      >
                        Reject
                      </button>
                    </div>
                  )
                )}
              </div>
            );
          })}
        </div>
      )}

      {overlays.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
          {overlays.slice(0, 8).map((ov) => (
            <div
              key={ov.overlay_id}
              style={{
                padding: "9px 11px",
                borderRadius: "9px",
                background: "#F5F5F7",
                fontSize: "12px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "8px",
                flexWrap: "wrap",
              }}
            >
              <div>
                <strong>{ov.case_id}</strong> · <code>{ov.item_tag_or_slot_key}</code> ·{" "}
                <code>{ov.exception_class}</code> ({ov.adjudication_status})
                <div style={{ fontSize: "11px", color: "#6E6E73", marginTop: "2px" }}>
                  {ov.expected_safe_system_verdict}
                </div>
              </div>
              <code style={{ fontSize: "11px", color: "#424245" }}>
                Ed25519 #{ov.notary_ed25519_sig_hex.slice(0, 12)}…
              </code>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

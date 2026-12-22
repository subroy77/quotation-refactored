/**
 * Leaf Panel #4 — Spec-Group Slot Configuration & 4-Chip Override Airlock Drawer
 * (`web/src/screens/demand/panels/SpecGroupConfigAndOverrideDrawer.tsx`, `<= 400` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Hosts migrated `LM-SPA-01` `data-testid="screen2-manual-drafts-and-override-airlock"` (`D-06 § 4.4`)
 * and enforces the `P-53` `RS485`-safe Wall-1 client currency pre-guard (`D-06 § 4.5 D`).
 */

import { useState } from "preact/hooks";
import type {
  CompositeVersionVectorDto,
  OverridePromotionScope,
  QuoteOverrideReasonKind,
} from "../../../types/demandGlassbox";
import { findWall1CurrencyViolation } from "../../../types/demandGlassbox";

export interface SpecGroupConfigAndOverrideDrawerProps {
  readonly quoteCaseUuid: string;
  readonly revisionLabel: string;
  readonly vLive: CompositeVersionVectorDto;
  readonly selectedSpecGroupId: string | null;
  readonly busy: boolean;
  readonly onSubmitSlotOverride: (draft: {
    readonly specGroupId: string;
    readonly slotId: string;
    readonly overrideValue: string;
    readonly reasonChip: QuoteOverrideReasonKind;
    readonly promotionScope: OverridePromotionScope | null;
    readonly justificationNote: string;
  }) => void;
}

const REASON_CHIPS: ReadonlyArray<{
  readonly code: QuoteOverrideReasonKind;
  readonly label: string;
  readonly description: string;
}> = [
  {
    code: "ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION",
    label: "Chip 1 · One-Off Customer Concession",
    description: "Case-scoped deviation without altering reusable catalog rules.",
  },
  {
    code: "SHOP_STOCK_OR_LEADTIME_WORKAROUND",
    label: "Chip 2 · Shop Stock / Lead-Time Workaround",
    description: "Temporary stock substitution preserving safety ceiling proofs.",
  },
  {
    code: "BROWNFIELD_EXISTING_SITE_HARDWARE",
    label: "Chip 3 · Brownfield Existing Site Hardware",
    description: "Drop-in fitment match for legacy installed nozzles or flanges.",
  },
  {
    code: "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE",
    label: "Chip 4 · Nominate Reusable Catalog / EPC Rule",
    description: "Stages a candidate rule nomination for Steward / Safety review.",
  },
];

export function SpecGroupConfigAndOverrideDrawer(props: SpecGroupConfigAndOverrideDrawerProps) {
  const { quoteCaseUuid, revisionLabel, vLive, selectedSpecGroupId, busy, onSubmitSlotOverride } =
    props;

  const [specGroupId, setSpecGroupId] = useState<string>(selectedSpecGroupId ?? "GRP-01");
  const [slotId, setSlotId] = useState<string>("WETTED_MOC");
  const [overrideValue, setOverrideValue] = useState<string>("SS316L");
  const [reasonChip, setReasonChip] = useState<QuoteOverrideReasonKind>(
    "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE"
  );
  const [promotionScope, setPromotionScope] = useState<OverridePromotionScope>(
    "CONSULTANT_SPEC_STANDARD"
  );
  const [justificationNote, setJustificationNote] = useState<string>(
    "RS485 isolated output and double-compression cable gland verified per buyer specification."
  );
  const [validationError, setValidationError] = useState<string | null>(null);

  const effectiveGroupId = selectedSpecGroupId && selectedSpecGroupId.trim()
    ? selectedSpecGroupId
    : specGroupId;

  function handleSubmit(): void {
    const cleanGroup = effectiveGroupId.trim();
    const cleanSlot = slotId.trim();
    const cleanVal = overrideValue.trim();
    const cleanNote = justificationNote.trim();
    if (!cleanGroup || !cleanSlot || !cleanVal) {
      setValidationError("Spec group ID, slot ID, and override token are required.");
      return;
    }
    if (cleanNote.length < 8) {
      setValidationError("Enter at least 8 characters of engineering justification.");
      return;
    }
    const leak = findWall1CurrencyViolation(`${cleanVal} ${cleanNote}`);
    if (leak) {
      setValidationError(
        `Wall 1 Commercial Firewall blocked "${leak}". Keep v1 technical overrides strictly currency-free.`
      );
      return;
    }
    setValidationError(null);
    onSubmitSlotOverride({
      specGroupId: cleanGroup,
      slotId: cleanSlot,
      overrideValue: cleanVal,
      reasonChip,
      promotionScope:
        reasonChip === "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE" ? promotionScope : null,
      justificationNote: cleanNote,
    });
  }

  return (
    <section
      class="ap-card"
      data-testid="screen2-manual-drafts-and-override-airlock"
      style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Spec-Group Slot Override &amp; 4-Chip Governance Airlock
          </h3>
          <div class="ap-tabular" style={{ fontSize: "11.5px", color: "#6E6E73", marginTop: "2px" }}>
            Case <code>{quoteCaseUuid.slice(0, 8)}…</code> · Rev <code>{revisionLabel}</code> · V_live=(
            {vLive.v_intake},{vLive.v_compliance},{vLive.v_bom},{vLive.v_sourcing},{vLive.v_pricing},
            {vLive.v_terms},{vLive.v_proposal})
          </div>
        </div>
        <span
          style={{
            fontSize: "11px",
            fontWeight: 600,
            padding: "3px 9px",
            borderRadius: "999px",
            background: "#E8F8EE",
            color: "#15803D",
          }}
        >
          T0 Safety Ceiling Invariant Enforced
        </span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "8px" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Spec Group ID</span>
          <input
            type="text"
            class="ap-input"
            value={effectiveGroupId}
            disabled={busy || Boolean(selectedSpecGroupId)}
            onInput={(e) => setSpecGroupId((e.target as HTMLInputElement).value)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Slot Identifier</span>
          <input
            type="text"
            class="ap-input"
            value={slotId}
            disabled={busy}
            onInput={(e) => setSlotId((e.target as HTMLInputElement).value)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>Override Token / Value</span>
          <input
            type="text"
            class="ap-input"
            value={overrideValue}
            disabled={busy}
            onInput={(e) => setOverrideValue((e.target as HTMLInputElement).value)}
          />
        </label>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "8px" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
          <span style={{ color: "#6E6E73" }}>4-Chip Override Reason</span>
          <select
            class="ap-select"
            data-testid="screen2-four-chip-override-select"
            value={reasonChip}
            disabled={busy}
            onChange={(e) =>
              setReasonChip((e.target as HTMLSelectElement).value as QuoteOverrideReasonKind)
            }
          >
            {REASON_CHIPS.map((c) => (
              <option key={c.code} value={c.code}>
                {c.label}
              </option>
            ))}
          </select>
        </label>

        {reasonChip === "NOMINATE_REUSABLE_CATALOG_OR_SPEC_RULE" && (
          <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
            <span style={{ color: "#6E6E73" }}>Nomination Promotion Scope</span>
            <select
              class="ap-select"
              value={promotionScope}
              disabled={busy}
              onChange={(e) =>
                setPromotionScope((e.target as HTMLSelectElement).value as OverridePromotionScope)
              }
            >
              <option value="CONSULTANT_SPEC_STANDARD">Consultant Spec Standard</option>
              <option value="BUYER_OR_END_USER_ACCOUNT">Buyer / End-User Account</option>
              <option value="GLOBAL_TENANT_CATALOG">Global Tenant Catalog</option>
            </select>
          </label>
        )}
      </div>

      <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
        <span style={{ color: "#6E6E73" }}>
          Technical Justification (P-53 Guard: RS485/RS232/RS422 admitted; currency literals blocked)
        </span>
        <textarea
          class="ap-input"
          rows={2}
          value={justificationNote}
          disabled={busy}
          onInput={(e) => setJustificationNote((e.target as HTMLTextAreaElement).value)}
          style={{ resize: "vertical", fontSize: "12px" }}
        />
      </label>

      {validationError && (
        <div
          role="alert"
          data-testid="override-wall1-validation-error"
          style={{
            padding: "8px 10px",
            borderRadius: "8px",
            background: "#FEF2F2",
            border: "1px solid rgba(215,0,21,0.25)",
            color: "#B91C1C",
            fontSize: "12px",
            fontWeight: 500,
          }}
        >
          {validationError}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
          {REASON_CHIPS.find((c) => c.code === reasonChip)?.description ?? ""}
        </span>
        <button
          type="button"
          class="ap-btn ap-btn-primary ap-btn-sm"
          disabled={busy}
          onClick={handleSubmit}
        >
          {busy ? "Re-Solving Physics…" : "Commit Override & Re-Solve"}
        </button>
      </div>
    </section>
  );
}

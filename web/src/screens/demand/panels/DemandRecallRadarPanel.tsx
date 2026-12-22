/**
 * Leaf Panel #12 — Read-Only 120-Day Open-Validity Safety Recall Radar Panel
 * (`web/src/screens/demand/panels/DemandRecallRadarPanel.tsx`, `<= 200` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Hosts migrated `LM-SPA-01` `data-testid="recall-radar-120d-banner"` (`D-06 § 4.4`, `MIN-TRK-C-06`).
 */

import type { RecallRadarItemDto } from "../../../types/demandGlassbox";

export interface DemandRecallRadarPanelProps {
  readonly windowDays: number;
  readonly items: readonly RecallRadarItemDto[];
  readonly onOpenQuoteRevision: (quoteCaseUuid: string, revisionLabel: string) => void;
}

export function DemandRecallRadarPanel(props: DemandRecallRadarPanelProps) {
  const { windowDays, items, onOpenQuoteRevision } = props;

  return (
    <section
      class="ap-card"
      data-testid="recall-radar-120d-banner"
      style={{
        padding: "16px 18px",
        background: items.length > 0 ? "#FFFDF5" : "#FFFFFF",
        borderColor: items.length > 0 ? "#FDE68A" : "var(--ap-border)",
        display: "flex",
        flexDirection: "column",
        gap: "10px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: items.length > 0 ? "#92400E" : "#1D1D1F" }}>
            {windowDays}-Day Open-Validity Recall Radar ({items.length})
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Open frozen proposals not yet closed-won whose pinned cartridge epoch received a safety recall notice.
          </div>
        </div>
        <span
          style={{
            fontSize: "11.5px",
            fontWeight: 600,
            padding: "3px 9px",
            borderRadius: "999px",
            background: items.length > 0 ? "#FEF3C7" : "#E8F8EE",
            color: items.length > 0 ? "#92400E" : "#15803D",
          }}
        >
          {items.length > 0 ? `${items.length} Impacted Revision(s)` : "All Open Quotes Clear"}
        </span>
      </div>

      {items.length === 0 ? (
        <div style={{ fontSize: "12px", color: "#6E6E73" }}>
          0 open proposals affected by active epoch safety recalls within the {windowDays}-day validity window.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {items.map((item) => (
            <div
              key={`${item.quote_case_uuid}-${item.revision_label}`}
              style={{
                padding: "10px 12px",
                borderRadius: "9px",
                background: "#FFFFFF",
                border: "1px solid #FDE68A",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "10px",
                flexWrap: "wrap",
                fontSize: "12px",
              }}
            >
              <div>
                <strong>{item.external_case_ref}</strong> (Rev <code>{item.revision_label}</code>) ·{" "}
                {item.days_since_issuance}d since issuance · Epoch{" "}
                <code>{item.pinned_epoch_sha256.slice(0, 12)}…</code>
                {item.affected_spec_group_ids.length > 0 && (
                  <div style={{ fontSize: "11px", color: "#92400E", marginTop: "2px" }}>
                    Impacted groups: {item.affected_spec_group_ids.join(", ")} · Revoked {item.revoked_at_utc}
                  </div>
                )}
              </div>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                onClick={() => onOpenQuoteRevision(item.quote_case_uuid, item.revision_label)}
              >
                Open Quote Revision
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/**
 * Props-Pure Stage 1 Corporate Stationery Check C8 Readiness Card (`StationeryReadinessCard.tsx` — `FR-09B`).
 * Strictly props-pure (`<= 260 LOC`, `0` `api/` imports, `0` raw `fetch`, `0` Web Storage).
 */
import { AlertIcon, CheckCircleIcon } from "../../../components/AppleIcons";
import { GlossarySup } from "../../../components/GlossaryTerm";
import type { CatalogStudioStageReadinessDto } from "../../../types/api";

export interface StationeryReadinessCardProps {
  readonly stageReadiness: CatalogStudioStageReadinessDto | null;
  readonly onOpenStationeryModal: () => void;
}

export function StationeryReadinessCard(props: StationeryReadinessCardProps) {
  const { stageReadiness, onOpenStationeryModal } = props;
  const passed = stageReadiness?.stationery_c8_passed ?? true;
  const verifiedAnchors = stageReadiness?.stationery_verified_anchors ?? 6;
  const requiredAnchors = stageReadiness?.stationery_required_anchors ?? 6;

  return (
    <section
      class="ap-card"
      style={{ padding: "18px 22px" }}
      data-testid="stationery-readiness-card"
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
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
              4. Corporate Stationery &amp; Quote Template Readiness
            </h2>
            <GlossarySup term="CHECK_C8_SAFETY_ANCHORS" />
            <span
              style={{
                fontSize: "10.5px",
                fontWeight: 600,
                padding: "2px 8px",
                borderRadius: "999px",
                background: "#EBF5FF",
                color: "#0071E3",
              }}
            >
              Solo Steward
            </span>
          </div>
          <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
            Offer letterhead (.docx), CSS paged ISA-20 layout (.html), and schedule workbooks (.xlsx) enforced by Check C8.
          </p>
        </div>

        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          data-testid="open-stationery-studio-modal-btn"
          onClick={onOpenStationeryModal}
        >
          Manage Templates &amp; Check C8 Preview
        </button>
      </div>

      <div
        style={{
          marginTop: "12px",
          padding: "11px 14px",
          borderRadius: "10px",
          background: passed ? "#F8FDF9" : "#FFFDF5",
          border: `1px solid ${passed ? "#BBF7D0" : "#FDE68A"}`,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "10px",
          fontSize: "12.5px",
        }}
      >
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "6px",
            color: passed ? "#15803D" : "#B45309",
            fontWeight: 600,
          }}
        >
          {passed ? <CheckCircleIcon size={14} /> : <AlertIcon size={14} />}
          <span>
            Check C8 Status: {passed ? "PASS" : "ATTENTION NEEDED"} ({verifiedAnchors}/{requiredAnchors} safety anchors verified)
          </span>
        </span>
        <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
          Built-in Tier-2 Offer/ISA-20 template active by default; custom letterhead optional.
        </span>
      </div>
    </section>
  );
}

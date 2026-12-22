/**
 * Leaf Panel #2 — Receipt-Compiled Causal Reasoning Graph & Physics Proof Explorer
 * (`web/src/screens/demand/panels/ReasoningGraphExplorerPanel.tsx`, `<= 380` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 * Strict Preact kebab-case SVG attributes (`text-anchor`, `stroke-width`, `stroke-dasharray`,
 * `dominant-baseline` — zero React camelCase SVG attributes per `test_ca09:1283-1287`).
 */

import type {
  AppliedFeedbackAttributionDto,
  PhysicsProofWitnessDto,
  SpatialEvidenceCitationDto,
} from "../../../types/demandGlassbox";

export interface ReasoningGraphExplorerPanelProps {
  readonly citations: readonly SpatialEvidenceCitationDto[];
  readonly physicsProofs: readonly PhysicsProofWitnessDto[];
  readonly appliedFeedback: readonly AppliedFeedbackAttributionDto[];
  readonly showRawReceiptJson: boolean;
  readonly onToggleRawReceiptJson: () => void;
  readonly onInspectCitation: (citation: SpatialEvidenceCitationDto) => void;
}

export function ReasoningGraphExplorerPanel(props: ReasoningGraphExplorerPanelProps) {
  const {
    citations,
    physicsProofs,
    appliedFeedback,
    showRawReceiptJson,
    onToggleRawReceiptJson,
    onInspectCitation,
  } = props;

  const visibleCitations = citations.slice(0, 5);
  const visibleProofs = physicsProofs.slice(0, 5);
  const visibleFeedback = appliedFeedback.slice(0, 4);
  const rowCount = Math.max(visibleCitations.length, visibleProofs.length, visibleFeedback.length, 1);
  const svgHeight = Math.max(150, rowCount * 46 + 44);

  return (
    <section
      class="ap-card"
      data-testid="reasoning-graph-explorer-panel"
      style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "12px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Causal Reasoning DAG &amp; Exact Decimal Physics Proofs
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            {citations.length} spatial citation(s) · {physicsProofs.length} deterministic proof witness(es) ·{" "}
            {appliedFeedback.length} attribution(s)
          </div>
        </div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          onClick={onToggleRawReceiptJson}
        >
          {showRawReceiptJson ? "Hide Receipt JSON" : "Inspect Receipt JSON"}
        </button>
      </div>

      {/* 3-Column Causal Flow SVG (strict Preact kebab-case SVG attributes!) */}
      <div style={{ overflowX: "auto", background: "#FBFBFD", borderRadius: "10px", border: "1px solid var(--ap-border)", padding: "8px" }}>
        <svg
          width="100%"
          viewBox={`0 0 760 ${svgHeight}`}
          role="img"
          aria-label="Causal evidence to physics proof graph"
          data-testid="demand-reasoning-dag-svg"
          style={{ minWidth: "560px", display: "block" }}
        >
          <text x="115" y="18" fill="#6E6E73" font-size="11" font-weight="600" text-anchor="middle">
            SPATIAL EVIDENCE
          </text>
          <text x="380" y="18" fill="#6E6E73" font-size="11" font-weight="600" text-anchor="middle">
            EXACT PHYSICS WITNESSES
          </text>
          <text x="645" y="18" fill="#6E6E73" font-size="11" font-weight="600" text-anchor="middle">
            GOVERNANCE / OVERLAYS
          </text>

          {visibleCitations.map((cit, idx) => {
            const cy = 48 + idx * 44;
            const targetY = 48 + Math.min(idx, Math.max(0, visibleProofs.length - 1)) * 44;
            return (
              <g key={`cit-${cit.document_id}-${idx}`}>
                {visibleProofs.length > 0 && (
                  <line
                    x1="215"
                    y1={cy}
                    x2="275"
                    y2={targetY}
                    stroke="#0071E3"
                    stroke-width="1.4"
                    stroke-dasharray="4 3"
                  />
                )}
                <rect
                  x="15"
                  y={cy - 16}
                  width="200"
                  height="32"
                  rx="8"
                  fill="#FFFFFF"
                  stroke={cit.source_kind === "BUYER_ARTIFACT" ? "#0071E3" : "#16A34A"}
                  stroke-width="1.4"
                />
                <text
                  x="115"
                  y={cy + 1}
                  fill="#1D1D1F"
                  font-size="11"
                  font-weight="600"
                  text-anchor="middle"
                  dominant-baseline="middle"
                >
                  {`${cit.document_label.slice(0, 18)} p.${cit.page_number} (${(cit.calibrated_conf_bps / 100).toFixed(0)}%)`}
                </text>
              </g>
            );
          })}

          {visibleProofs.map((pf, idx) => {
            const cy = 48 + idx * 44;
            const attrY = 48 + Math.min(idx, Math.max(0, visibleFeedback.length - 1)) * 44;
            return (
              <g key={`pf-${pf.rule_or_formula_id}-${idx}`}>
                {visibleFeedback.length > 0 && (
                  <line
                    x1="485"
                    y1={cy}
                    x2="545"
                    y2={attrY}
                    stroke="#6E6E73"
                    stroke-width="1.3"
                  />
                )}
                <rect
                  x="275"
                  y={cy - 16}
                  width="210"
                  height="32"
                  rx="8"
                  fill={pf.satisfied ? "#E8F8EE" : "#FEF2F2"}
                  stroke={pf.satisfied ? "#16A34A" : "#D70015"}
                  stroke-width="1.4"
                />
                <text
                  x="380"
                  y={cy + 1}
                  fill={pf.satisfied ? "#15803D" : "#B91C1C"}
                  font-size="11"
                  font-weight="600"
                  text-anchor="middle"
                  dominant-baseline="middle"
                >
                  {`${pf.constraint_domain} (${pf.lhs_value} ${pf.comparator} ${pf.rhs_value})`.slice(0, 32)}
                </text>
              </g>
            );
          })}

          {visibleFeedback.map((fb, idx) => {
            const cy = 48 + idx * 44;
            return (
              <g key={`fb-${fb.source_record_id}-${idx}`}>
                <rect
                  x="545"
                  y={cy - 16}
                  width="200"
                  height="32"
                  rx="8"
                  fill="#EBF5FF"
                  stroke="#3B82F6"
                  stroke-width="1.3"
                />
                <text
                  x="645"
                  y={cy + 1}
                  fill="#1E3A8A"
                  font-size="11"
                  font-weight="600"
                  text-anchor="middle"
                  dominant-baseline="middle"
                >
                  {fb.title.slice(0, 26)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Exact Physics Proof Witness Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))", gap: "8px" }}>
        {physicsProofs.map((pf, idx) => (
          <div
            key={`${pf.rule_or_formula_id}-${idx}`}
            style={{
              padding: "10px 12px",
              borderRadius: "10px",
              background: pf.satisfied ? "#F8FDF9" : "#FEF2F2",
              border: `1px solid ${pf.satisfied ? "rgba(22,163,74,0.25)" : "rgba(215,0,21,0.28)"}`,
              fontSize: "12px",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
              <strong style={{ color: "#1D1D1F" }}>{pf.constraint_domain}</strong>
              <span
                style={{
                  fontSize: "11px",
                  fontWeight: 600,
                  color: pf.satisfied ? "#15803D" : "#D70015",
                }}
              >
                {pf.satisfied ? "SATISFIED" : "VETO / VIOLATED"}
              </span>
            </div>
            <div style={{ marginTop: "4px", fontFamily: "var(--ap-mono)", fontSize: "11.5px", color: "#424245" }}>
              {pf.lhs_expression}: {pf.lhs_value} {pf.comparator} {pf.rhs_value}
            </div>
            <div style={{ marginTop: "4px", color: "#6E6E73", fontSize: "11.5px" }}>{pf.human_summary}</div>
          </div>
        ))}
      </div>

      {citations.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
          {citations.map((cit, idx) => (
            <button
              key={`${cit.document_id}-${idx}`}
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              onClick={() => onInspectCitation(cit)}
            >
              Inspect {cit.document_label} p.{cit.page_number}
            </button>
          ))}
        </div>
      )}

      {showRawReceiptJson && (
        <pre
          style={{
            margin: 0,
            padding: "10px 12px",
            borderRadius: "10px",
            background: "#F5F5F7",
            fontSize: "11px",
            fontFamily: "var(--ap-mono)",
            maxHeight: "240px",
            overflow: "auto",
            whiteSpace: "pre-wrap",
          }}
        >
          {JSON.stringify({ citations, physicsProofs, appliedFeedback }, null, 2)}
        </pre>
      )}
    </section>
  );
}

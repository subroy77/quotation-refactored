/**
 * SupplyCausalProofDagPanel.tsx — Glassbox 3-Column Causal Proof DAG (`N20` / `S-06`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports, ZERO `BpsCanvasViewport` imports.
 * Uses strict kebab-case SVG attributes (`stroke-width`, `text-anchor`, etc.).
 */
import { useMemo, useState } from "preact/hooks";
import type { CausalProofDagNodeDto, FamilyCausalProofDagDto } from "../../../types/api";

export interface SupplyCausalProofDagPanelProps {
  readonly dag: FamilyCausalProofDagDto | null;
  readonly isLoading?: boolean;
  readonly errorMessage?: string | null;
  readonly onRefresh?: () => void;
  readonly onJumpToBbox?: (target: {
    artifactId: string;
    pageNumber: number;
    normBbox: [number, number, number, number];
    label: string;
  }) => void;
}

interface PositionedNode {
  readonly node: CausalProofDagNodeDto;
  readonly x: number;
  readonly y: number;
}

const COLUMN_X: Record<CausalProofDagNodeDto["layer_kind"], number> = {
  RAW_PDF_ANCHOR: 24,
  INFERENCE_RULE: 248,
  PUBLISHED_SPEC: 472,
};

const NODE_W = 196;
const NODE_H = 54;

export function SupplyCausalProofDagPanel(props: SupplyCausalProofDagPanelProps) {
  const { dag, isLoading = false, errorMessage = null, onRefresh, onJumpToBbox } = props;
  const [showRawJson, setShowRawJson] = useState(false);

  const layout = useMemo(() => {
    if (!dag) {
      return { positioned: [] as PositionedNode[], byId: new Map<string, PositionedNode>(), svgH: 200 };
    }
    const groups: Record<CausalProofDagNodeDto["layer_kind"], CausalProofDagNodeDto[]> = {
      RAW_PDF_ANCHOR: [],
      INFERENCE_RULE: [],
      PUBLISHED_SPEC: [],
    };
    for (const n of dag.nodes) {
      const bucket = groups[n.layer_kind] ?? groups.INFERENCE_RULE;
      bucket.push(n);
    }
    const maxRows = Math.max(
      groups.RAW_PDF_ANCHOR.length,
      groups.INFERENCE_RULE.length,
      groups.PUBLISHED_SPEC.length,
      1
    );
    const positioned: PositionedNode[] = [];
    const byId = new Map<string, PositionedNode>();
    (["RAW_PDF_ANCHOR", "INFERENCE_RULE", "PUBLISHED_SPEC"] as const).forEach((colKind) => {
      groups[colKind].forEach((node, idx) => {
        const item: PositionedNode = {
          node,
          x: COLUMN_X[colKind],
          y: 34 + idx * 72,
        };
        positioned.push(item);
        byId.set(node.node_id, item);
      });
    });
    return {
      positioned,
      byId,
      svgH: Math.max(180, 48 + maxRows * 72),
    };
  }, [dag]);

  return (
    <section class="glassbox-card" data-testid="supply-causal-proof-dag-panel">
      <div class="glassbox-card-header">
        <div>
          <h4>Causal Proof DAG {dag ? `— ${dag.family_code} (${dag.variant_partition_key})` : ""}</h4>
          <p class="glassbox-muted">
            Click any PDF premise node to jump directly to its audited bounding box in Screen 5A.
          </p>
        </div>
        <div class="glassbox-header-actions">
          {onRefresh && (
            <button
              type="button"
              class="btn-secondary btn-sm"
              disabled={isLoading}
              onClick={onRefresh}
              data-testid="causal-dag-refresh-btn"
            >
              {isLoading ? "Loading DAG..." : "Refresh DAG"}
            </button>
          )}
          <button
            type="button"
            class="btn-secondary btn-sm"
            onClick={() => setShowRawJson((prev) => !prev)}
            data-testid="causal-dag-toggle-json-btn"
          >
            {showRawJson ? "Hide Raw Proof JSON" : "Raw Causal Proof JSON"}
          </button>
        </div>
      </div>

      {errorMessage && (
        <div class="glassbox-inline-error" role="alert">
          {errorMessage}
        </div>
      )}

      {!dag && !errorMessage && (
        <p class="glassbox-muted">Select a family partition to inspect its end-to-end causal proof.</p>
      )}

      {dag && (
        <div class="causal-dag-svg-wrap">
          <svg
            viewBox={`0 0 692 ${layout.svgH}`}
            width="100%"
            role="img"
            aria-label="Three-column supply causal proof directed acyclic graph"
          >
            <text x="122" y="18" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">
              Raw PDF Premise
            </text>
            <text x="346" y="18" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">
              Inference / Guard Rule
            </text>
            <text x="570" y="18" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">
              Published Supply Spec
            </text>

            {dag.edges.map((edge) => {
              const src = layout.byId.get(edge.from_node_id);
              const dst = layout.byId.get(edge.to_node_id);
              if (!src || !dst) {
                return null;
              }
              const x1 = src.x + NODE_W;
              const y1 = src.y + NODE_H / 2;
              const x2 = dst.x;
              const y2 = dst.y + NODE_H / 2;
              const midX = Math.round((x1 + x2) / 2);
              return (
                <g key={edge.edge_id}>
                  <path
                    d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke="#64748b"
                    stroke-width="1.5"
                  />
                </g>
              );
            })}

            {layout.positioned.map(({ node, x, y }) => {
              const hasBbox =
                Boolean(node.artifact_id) &&
                typeof node.page_number === "number" &&
                Array.isArray(node.norm_bbox) &&
                node.norm_bbox.length === 4;
              const fill =
                node.layer_kind === "RAW_PDF_ANCHOR"
                  ? "#eff6ff"
                  : node.layer_kind === "INFERENCE_RULE"
                    ? "#fefce8"
                    : "#ecfdf5";
              const stroke =
                node.layer_kind === "RAW_PDF_ANCHOR"
                  ? "#2563eb"
                  : node.layer_kind === "INFERENCE_RULE"
                    ? "#d97706"
                    : "#059669";

              return (
                <g
                  key={node.node_id}
                  style={hasBbox ? "cursor:pointer" : undefined}
                  onClick={() => {
                    if (
                      hasBbox &&
                      onJumpToBbox &&
                      node.artifact_id &&
                      typeof node.page_number === "number" &&
                      node.norm_bbox
                    ) {
                      onJumpToBbox({
                        artifactId: node.artifact_id,
                        pageNumber: node.page_number,
                        normBbox: node.norm_bbox,
                        label: node.label,
                      });
                    }
                  }}
                >
                  <rect
                    x={x}
                    y={y}
                    width={NODE_W}
                    height={NODE_H}
                    rx="6"
                    fill={fill}
                    stroke={stroke}
                    stroke-width="1.5"
                  />
                  <text x={x + 10} y={y + 21} font-size="11" font-weight="600" fill="#0f172a">
                    {node.label.slice(0, 28)}
                  </text>
                  <text x={x + 10} y={y + 39} font-size="10" fill="#475569">
                    {(hasBbox
                      ? `PDF p.${node.page_number} (click bbox)`
                      : node.detail ?? node.node_id
                    ).slice(0, 32)}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}

      {showRawJson && dag && (
        <pre class="glassbox-json-pre" data-testid="causal-dag-raw-json">
          {JSON.stringify(dag.raw_json ?? dag, null, 2)}
        </pre>
      )}
    </section>
  );
}

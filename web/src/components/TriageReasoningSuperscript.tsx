/**
 * Stage W5 Triage Explainability Provenance Badge & Reasoning Superscript (`TriageReasoningSuperscript.tsx`).
 *
 * Visually distinct from `<GlossarySup />` (which shows static gray `?` definitions):
 * Renders a compact `Tier A` / `Tier B` engine pill + 1-line rationale summary and a
 * clickable indigo/cobalt `✦` reasoning popover exposing per-slice rationales,
 * cited block lexoranks, 6-domain authority vectors, unit ranges, Tier A hint deltas,
 * and W3C `trace_id` (`CLAIM-FR08-08`, `0` Web Storage, `0` raw HTML injection).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import type {
  ProposedArtifactSliceDto,
  SourceTriageProposalDto,
  TriageExplainabilityProvenanceDto,
} from "../types/api";

export interface TriageReasoningSuperscriptProps {
  provenance?: TriageExplainabilityProvenanceDto | null;
  proposal?: SourceTriageProposalDto | null;
  slices: ProposedArtifactSliceDto[];
  w3cTraceId?: string | null;
}

function formatSliceUnitsCompact(units: number[]): string {
  if (!units || units.length === 0) return "—";
  const sorted = Array.from(new Set(units)).sort((a, b) => a - b);
  const first = sorted[0];
  if (first === undefined) return "—";
  const ranges: string[] = [];
  let start = first;
  let prev = first;
  for (let i = 1; i < sorted.length; i += 1) {
    const curr = sorted[i];
    if (curr === undefined) continue;
    if (curr === prev + 1) {
      prev = curr;
    } else {
      ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
      start = curr;
      prev = curr;
    }
  }
  ranges.push(start === prev ? `${start}` : `${start}-${prev}`);
  return ranges.join(", ");
}

export function TriageReasoningSuperscript(props: TriageReasoningSuperscriptProps) {
  const { provenance, proposal, slices, w3cTraceId } = props;
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(ev: KeyboardEvent): void {
      if (ev.key === "Escape") setOpen(false);
    }
    function onDocClick(ev: MouseEvent): void {
      if (containerRef.current && !containerRef.current.contains(ev.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDocClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDocClick);
    };
  }, [open]);

  const effectiveTier =
    provenance?.triage_tier ||
    proposal?.triage_tier ||
    (proposal?.adapter_name?.startsWith("llm") || proposal?.adapter_name?.includes("copilot")
      ? "TIER_B"
      : "TIER_A");
  const isTierB = effectiveTier === "TIER_B";
  const modelName = provenance?.model_deployment_name || proposal?.model_deployment_name || "gpt-4.1-mini";
  const tierLabel = isTierB ? `Tier B (${modelName})` : "Tier A (₹0 Deterministic)";

  const leadSliceRationale = slices.find((s) => (s.rationale_summary || "").trim())?.rationale_summary?.trim() || "";
  const summaryLine =
    (provenance?.triage_rationale_summary || "").trim() ||
    (proposal?.triage_rationale_summary || "").trim() ||
    leadSliceRationale ||
    (slices[0]
      ? `${slices[0].target_family_code} (${slices[0].slice_role}) across pages ${formatSliceUnitsCompact(slices[0].unit_indices)}`
      : "No structural rationale recorded yet.");

  const hintDelta = provenance?.tier_a_hint_delta ?? proposal?.tier_a_hint_delta ?? null;
  const traceId = w3cTraceId || provenance?.w3c_trace_id || proposal?.w3c_trace_id || null;

  return (
    <div
      ref={containerRef}
      style={{
        position: "relative",
        display: "flex",
        flexDirection: "column",
        gap: "4px",
        marginTop: "4px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "6px" }}>
        <span
          data-testid="triage-tier-badge"
          style={{
            display: "inline-flex",
            alignItems: "center",
            padding: "1px 7px",
            borderRadius: "999px",
            fontSize: "10.5px",
            fontWeight: 600,
            letterSpacing: "0.01em",
            background: isTierB ? "#EEF2FF" : "#ECFEFF",
            color: isTierB ? "#3730A3" : "#155E75",
            border: isTierB ? "1px solid rgba(79,70,229,0.22)" : "1px solid rgba(14,116,144,0.20)",
            whiteSpace: "nowrap",
          }}
        >
          {tierLabel}
        </span>

        <span
          style={{
            fontSize: "12px",
            color: "#424245",
            lineHeight: 1.35,
            maxWidth: "560px",
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
          title={summaryLine}
        >
          {summaryLine}
        </span>

        <button
          type="button"
          data-testid="triage-reasoning-sup"
          aria-expanded={open}
          aria-label="Inspect AI triage reasoning and slice citations"
          onClick={(e) => {
            e.stopPropagation();
            setOpen((prev) => !prev);
          }}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "3px",
            padding: "1px 6px",
            borderRadius: "999px",
            border: "1px solid rgba(79, 70, 229, 0.35)",
            background: open ? "#4338CA" : "#EEF2FF",
            color: open ? "#FFFFFF" : "#4338CA",
            fontSize: "10.5px",
            fontWeight: 700,
            cursor: "pointer",
            verticalAlign: "super",
          }}
        >
          <span>✦</span>
          <span>Why</span>
        </button>
      </div>

      {open && (
        <div
          role="dialog"
          aria-label="Triage Provenance and Slice Citations"
          data-testid="triage-reasoning-popover"
          onClick={(e) => e.stopPropagation()}
          style={{
            position: "relative",
            zIndex: 30,
            marginTop: "4px",
            padding: "12px 14px",
            borderRadius: "12px",
            border: "1px solid rgba(79, 70, 229, 0.24)",
            background: "#FFFFFF",
            boxShadow: "0 12px 32px rgba(15, 23, 42, 0.14)",
            fontSize: "12px",
            color: "#1D1D1F",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
            <strong style={{ fontSize: "12.5px", color: "#312E81" }}>
              {tierLabel} · Reasoning &amp; Evidence
            </strong>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              style={{ padding: "2px 7px", fontSize: "11px" }}
              onClick={() => setOpen(false)}
            >
              Close
            </button>
          </div>

          <div style={{ fontSize: "12px", color: "#334155", lineHeight: 1.45 }}>
            {summaryLine}
          </div>

          {hintDelta && (
            <div
              style={{
                padding: "6px 9px",
                borderRadius: "8px",
                background: "#F8FAFC",
                border: "1px solid rgba(0,0,0,0.06)",
                fontSize: "11.5px",
                color: "#475569",
              }}
            >
              <strong>Tier A Hint Comparison:</strong> {hintDelta.delta_summary} (
              {hintDelta.tier_a_confidence_bps} bps, {hintDelta.tier_a_evidence_band || "N/A"})
            </div>
          )}

          {slices.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              {slices.map((sl, idx) => (
                <div
                  key={`${sl.target_family_code}-${idx}`}
                  style={{
                    padding: "8px 10px",
                    borderRadius: "8px",
                    background: "#FBFBFD",
                    border: "1px solid rgba(0,0,0,0.07)",
                    display: "flex",
                    flexDirection: "column",
                    gap: "4px",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "6px" }}>
                    <span style={{ fontWeight: 600 }}>
                      {sl.target_family_code} ({sl.variant_partition_key}) · {sl.slice_role}
                    </span>
                    <span class="ap-tabular" style={{ color: "#6E6E73", fontSize: "11px" }}>
                      {sl.slice_topology} · pages {formatSliceUnitsCompact(sl.unit_indices)}
                    </span>
                  </div>
                  {sl.rationale_summary && (
                    <div style={{ color: "#424245", fontSize: "11.5px" }}>{sl.rationale_summary}</div>
                  )}
                  <div style={{ fontSize: "11px", color: "#475569" }}>
                    Authority: G={sl.authority_vector.t_grammar}, P={sl.authority_vector.t_physics}, S=
                    {sl.authority_vector.t_statutory}, A={sl.authority_vector.t_accessories}, M=
                    {sl.authority_vector.t_marketing}, E={sl.authority_vector.t_enclosure}
                  </div>
                  {sl.cited_block_lexoranks && sl.cited_block_lexoranks.length > 0 && (
                    <div style={{ fontSize: "11px", color: "#4338CA", fontFamily: "monospace" }}>
                      Citations: {sl.cited_block_lexoranks.slice(0, 6).join(", ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {traceId && (
            <div style={{ fontSize: "10.5px", color: "#6E6E73", fontFamily: "monospace" }}>
              W3C trace_id: {traceId}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

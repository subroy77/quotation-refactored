/**
 * Shared Plain-English Virtual Page-Set Slice Editor (`SliceRowEditor.tsx` — μ M1-UI Part 2C).
 *
 * Replaces BOTH copy-pasted 7-column raw SQL enum tables in `Screen5ATriageStudio.tsx`
 * (Splits & Typos review AND Green Re-open/Edit):
 * - Clean stacked rows: Family Code · Plain-English Role · Pages (`1-32` or `All`) · Quick Look · Remove
 * - Auto-infers `SliceTopologyCode` silently from the page range (`FULL_ARTIFACT` / `CONTIGUOUS_RANGE` / `SPARSE_PAGE_SET`)
 * - Tucks `Shared Co-Printed Pages` toggle (+ `Selector Hint` only when ON) & `Variant Partition` (`ROOT`)
 *   into collapsible `Advanced Row Options ›` (`0` visual clutter on 95% of brochures).
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import type {
  ProposedArtifactSliceDto,
  SliceAuthorityRoleCode,
  SliceTopologyCode,
} from "../types/api";
import { ChevronRightIcon } from "./AppleIcons";

export const PLAIN_ROLE_OPTIONS: Array<{ value: SliceAuthorityRoleCode; label: string; shortLabel: string }> = [
  { value: "C1_GENERATIVE_MASTER", label: "Primary Master", shortLabel: "Primary" },
  { value: "C1_SUMMARY_COMPANION", label: "Summary Companion", shortLabel: "Summary" },
  { value: "C2_EXTENSION_SUPPLEMENT", label: "Supplement / Accessories", shortLabel: "Supplement" },
  { value: "C3_PARTNER_OEM_MASTER", label: "Partner OEM Master", shortLabel: "Partner OEM" },
  { value: "C4_MARKET_COMPENDIUM", label: "Overview Catalog", shortLabel: "Overview" },
  { value: "S1_2_IOM_MANUAL", label: "Installation / O&M Manual", shortLabel: "IOM Manual" },
  { value: "S1_6_STATUTORY_CERT", label: "Statutory Certificate", shortLabel: "Certificate" },
];

export function humanizeSliceRole(role: SliceAuthorityRoleCode): string {
  return PLAIN_ROLE_OPTIONS.find((opt) => opt.value === role)?.label ?? role;
}

export function humanizeSliceRoleShort(role: SliceAuthorityRoleCode): string {
  return PLAIN_ROLE_OPTIONS.find((opt) => opt.value === role)?.shortLabel ?? role;
}

export interface SliceRowEditorProps {
  slices: ProposedArtifactSliceDto[];
  totalUnits: number;
  disabled: boolean;
  onFormatUnits: (units: number[]) => string;
  onParseUnits: (expr: string, maxUnits: number) => number[];
  onInferTopology: (units: number[], totalUnits: number, currentTopology: SliceTopologyCode) => SliceTopologyCode;
  onPatchSlice: (index: number, patch: Partial<ProposedArtifactSliceDto>) => void;
  onAddSlice: () => void;
  onRemoveSlice: (index: number) => void;
  onQuickLook?: () => void;
  revisionToken?: string | number;
}

export function SliceRowEditor(props: SliceRowEditorProps) {
  const {
    slices,
    totalUnits,
    disabled,
    onFormatUnits,
    onParseUnits,
    onInferTopology,
    onPatchSlice,
    onAddSlice,
    onRemoveSlice,
    onQuickLook,
    revisionToken,
  } = props;

  const [pagesDraftByIdx, setPagesDraftByIdx] = useState<Record<number, string>>({});
  const [pagesErrorByIdx, setPagesErrorByIdx] = useState<Record<number, string | null>>({});

  useEffect(() => {
    setPagesDraftByIdx({});
    setPagesErrorByIdx({});
  }, [revisionToken]);

  return (
    <div data-testid="slice-row-editor" style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
      {slices.map((sl, idx) => {
        const isCoPrinted = sl.slice_topology === "CO_PRINTED_SHARED_PAGES";
        const hasPartition = Boolean(sl.variant_partition_key && sl.variant_partition_key !== "ROOT");
        const hasHint = Boolean(sl.family_selector_hint && sl.family_selector_hint.trim());
        const advancedTags: string[] = [];
        if (hasPartition) advancedTags.push(`Partition ${sl.variant_partition_key}`);
        if (isCoPrinted) advancedTags.push("Co-Printed");
        else if (hasHint) advancedTags.push("Selector Hint");
        const hasAdvancedValues = advancedTags.length > 0;
        const displayedPages = pagesDraftByIdx[idx] ?? onFormatUnits(sl.unit_indices);
        const pagesErr = pagesErrorByIdx[idx] ?? null;

        return (
          <div
            key={idx}
            style={{
              background: "#F5F5F7",
              border: "1px solid rgba(0,0,0,0.07)",
              borderRadius: "12px",
              padding: "12px",
              display: "flex",
              flexDirection: "column",
              gap: "8px",
            }}
          >
            <div class="ap-slice-grid">
              <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>
                Family Code
                <input
                  type="text"
                  class="ap-input"
                  value={sl.target_family_code}
                  placeholder="e.g. FAMILY_CODE"
                  disabled={disabled}
                  onInput={(e) =>
                    onPatchSlice(idx, {
                      target_family_code: (e.target as HTMLInputElement).value.toUpperCase(),
                    })
                  }
                  style={{ fontWeight: 600, background: "#FFFFFF" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>
                Role
                <select
                  class="ap-select"
                  value={sl.slice_role}
                  disabled={disabled}
                  onChange={(e) =>
                    onPatchSlice(idx, {
                      slice_role: (e.target as HTMLSelectElement).value as SliceAuthorityRoleCode,
                    })
                  }
                  style={{ background: "#FFFFFF" }}
                >
                  {PLAIN_ROLE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px", color: "#6E6E73", fontWeight: 500 }}>
                Pages (1–{totalUnits})
                <input
                  type="text"
                  class="ap-input ap-tabular"
                  value={displayedPages}
                  placeholder={`1-${totalUnits}`}
                  disabled={disabled}
                  onInput={(e) => {
                    const raw = (e.target as HTMLInputElement).value;
                    setPagesDraftByIdx((prev) => ({ ...prev, [idx]: raw }));
                    const trimmed = raw.trim();
                    if (!trimmed) {
                      setPagesErrorByIdx((prev) => ({ ...prev, [idx]: `Enter pages between 1 and ${totalUnits}` }));
                      return;
                    }
                    const parsed =
                      trimmed.toLowerCase() === "all"
                        ? Array.from({ length: Math.max(1, totalUnits) }, (_, k) => k + 1)
                        : onParseUnits(trimmed, totalUnits);
                    if (parsed.length > 0) {
                      setPagesErrorByIdx((prev) => ({ ...prev, [idx]: null }));
                      const nextTop = onInferTopology(parsed, totalUnits, sl.slice_topology);
                      onPatchSlice(idx, {
                        unit_indices: parsed,
                        unit_start: parsed[0] ?? 1,
                        unit_end: parsed[parsed.length - 1] ?? totalUnits,
                        slice_topology: nextTop,
                      });
                    } else {
                      setPagesErrorByIdx((prev) => ({
                        ...prev,
                        [idx]: `Use ranges like 1-${Math.min(4, totalUnits)} or "all"`,
                      }));
                    }
                  }}
                  onBlur={() => {
                    if (!pagesErrorByIdx[idx]) {
                      setPagesDraftByIdx((prev) => {
                        const next = { ...prev };
                        delete next[idx];
                        return next;
                      });
                    }
                  }}
                  style={{
                    background: "#FFFFFF",
                    borderColor: pagesErr ? "#D70015" : undefined,
                  }}
                />
                {pagesErr && (
                  <span style={{ fontSize: "11px", color: "#D70015", fontWeight: 500 }}>{pagesErr}</span>
                )}
              </label>

              <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                {onQuickLook && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    onClick={onQuickLook}
                    title="Inspect pages in 300-DPI Quick Look"
                  >
                    Quick Look
                  </button>
                )}
                {slices.length > 1 && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-danger-ghost ap-btn-sm"
                    disabled={disabled}
                    onClick={() => onRemoveSlice(idx)}
                    title="Remove slice row"
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>

            <details open={hasAdvancedValues} style={{ fontSize: "12px", color: "#6E6E73" }}>
              <summary
                style={{
                  cursor: "pointer",
                  fontWeight: 500,
                  color: "#424245",
                  userSelect: "none",
                  listStyle: "none",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "5px",
                }}
              >
                <span class="ap-chevron">
                  <ChevronRightIcon size={12} />
                </span>
                <span>Advanced Row Options</span>
                {advancedTags.length > 0 && (
                  <span style={{ marginLeft: "4px", color: "#0071E3", fontWeight: 600 }}>
                    ({advancedTags.join(" · ")})
                  </span>
                )}
              </summary>
              <div
                style={{
                  marginTop: "8px",
                  paddingTop: "8px",
                  borderTop: "1px solid rgba(0,0,0,0.06)",
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
                  gap: "10px",
                  alignItems: "center",
                }}
              >
                <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
                  Variant Partition Key
                  <input
                    type="text"
                    class="ap-input"
                    value={sl.variant_partition_key}
                    placeholder="ROOT"
                    disabled={disabled}
                    onInput={(e) =>
                      onPatchSlice(idx, {
                        variant_partition_key: (e.target as HTMLInputElement).value.toUpperCase() || "ROOT",
                      })
                    }
                    style={{ background: "#FFFFFF" }}
                  />
                </label>

                <div style={{ display: "flex", alignItems: "center", gap: "9px", fontSize: "12px", color: "#1D1D1F", paddingTop: "14px" }}>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={isCoPrinted}
                    aria-label="Shared Co-Printed Pages"
                    disabled={disabled}
                    class={`ap-switch ap-switch-sm${isCoPrinted ? " on" : ""}`}
                    onClick={() => {
                      const nextChecked = !isCoPrinted;
                      const nextTop = nextChecked
                        ? "CO_PRINTED_SHARED_PAGES"
                        : onInferTopology(sl.unit_indices, totalUnits, "FULL_ARTIFACT");
                      onPatchSlice(idx, {
                        slice_topology: nextTop,
                        family_selector_hint: nextChecked ? sl.family_selector_hint ?? "" : null,
                      });
                    }}
                  />
                  <span>Shared Co-Printed Pages</span>
                </div>

                {isCoPrinted && (
                  <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "11.5px" }}>
                    Co-Printed Selector Hint (Required)
                    <input
                      type="text"
                      class="ap-input"
                      value={sl.family_selector_hint ?? ""}
                      placeholder="e.g. Right column / Model FGSI"
                      disabled={disabled}
                      onInput={(e) =>
                        onPatchSlice(idx, {
                          family_selector_hint: (e.target as HTMLInputElement).value || null,
                        })
                      }
                      style={{ background: "#FFFFFF" }}
                    />
                  </label>
                )}
              </div>
            </details>
          </div>
        );
      })}

      <div>
        <button
          type="button"
          class="ap-btn ap-btn-ghost ap-btn-sm"
          disabled={disabled}
          onClick={onAddSlice}
        >
          + Add Slice
        </button>
      </div>
    </div>
  );
}

/**
 * Props-Pure Multi-Hop Physics-Typed SVG Coupling Graph, Interactive Railroad Branch Spine,
 * Live Bijective Decode / OEM Duty Strip & Optional Code X-Ray (`MorphologyAndCouplingGraph.tsx`).
 *
 * Reusable across `ATLAS_5B` (Screen 5B), `LIVE_REASONING` (Mode 5C / Screen 2), and `UAT_DIFF` (Screen 3 / Canary)
 * with 0 external npm graph libraries, 0 browser persistence, and 0 network calls inside the panel (`FG-15`).
 */

import { useEffect, useMemo, useState } from "preact/hooks";
import type {
  CompiledFamilyExplorerDetailDto,
  CompiledFamilyMorphologyAstDto,
  DecodeModelCodeResponseDto,
  EvaluateOemDutyResponseDto,
  MorphologyGraphModeCode,
  MorphologySlotAstDto,
  RollingBuildWorkspaceSummaryDto,
  SpatialProvenanceRefDto,
} from "../../../types/api";

export interface MorphologyAndCouplingGraphProps {
  detail: CompiledFamilyExplorerDetailDto;
  workspace: RollingBuildWorkspaceSummaryDto | null;
  knownFamilyCodes: readonly string[];
  mode?: MorphologyGraphModeCode;
  xrayEnabled: boolean;
  onToggleXray: () => void;
  onSelectFamily: (familyCode: string, partitionKey: string) => void;
  onJumpToProvenance: (prov: SpatialProvenanceRefDto, label: string) => void;
  onDecodeModelCode: (params: {
    familyCode: string;
    partition: string;
    modelCode?: string;
    assignment?: Record<string, string>;
    expectedModelCode?: string;
  }) => Promise<DecodeModelCodeResponseDto>;
  onEvaluateOemDuty: (params: {
    familyCode: string;
    partition: string;
    pressureBarG: string;
    tempC: string;
    sg?: string;
    hazardousAreaRequired: boolean;
  }) => Promise<EvaluateOemDutyResponseDto>;
}

type SlotReasonSource = "DEFAULT_BASELINE" | "EXPLICIT_FACT" | "BRANCH_DERIVED" | "SPECIFY_ABSTAIN";

interface XrayTargetMeta {
  title: string;
  uiComponent: string;
  apiRoute: string;
  coreFunction: string;
  pgStorage: string;
}

interface GraphEdgeVisual {
  from: string;
  to: string;
  kind: string;
  rationale: string;
  stroke: string;
  dash: string;
  badgeText: string;
  bidirectional: boolean;
}

function edgeVisualStyle(kind: string): {
  stroke: string;
  dash: string;
  badgeText: string;
  bidirectional: boolean;
} {
  switch (kind) {
    case "C2_ACCESSORY_TO_C1_HOST":
      return {
        stroke: "#0D9488",
        dash: "6 4",
        badgeText: "Clamp-On C2",
        bidirectional: false,
      };
    case "COUPLED_COMPANION":
      return {
        stroke: "#4F46E5",
        dash: "",
        badgeText: "Wetted Shield",
        bidirectional: false,
      };
    case "MUST_ATTACH":
      return {
        stroke: "#D97706",
        dash: "",
        badgeText: "MUST_ATTACH Ex",
        bidirectional: false,
      };
    case "X_COUPLED_PEER":
      return {
        stroke: "#B45309",
        dash: "",
        badgeText: "✕ Coupled Peer",
        bidirectional: false,
      };
    default:
      return {
        stroke: "#7C3AED",
        dash: "4 3",
        badgeText: "Statutory / Series Cousin",
        bidirectional: true,
      };
  }
}

function isSpecifyToken(tok: string, label: string): boolean {
  const up = tok.trim().toUpperCase();
  const lowLbl = label.toLowerCase();
  return (
    up === "O" ||
    up.includes("SPECIFY") ||
    lowLbl.startsWith("other") ||
    lowLbl.includes("specify")
  );
}

function buildInitialAssignment(ast: CompiledFamilyMorphologyAstDto): {
  assignment: Record<string, string>;
  branchToken: string;
} {
  const out: Record<string, string> = {};
  let branchToken = "";
  for (const s of ast.slots) {
    const firstTok = s.options[0]?.code_token ?? "";
    if (firstTok) {
      out[s.slot_id] = firstTok;
    }
    if (s.is_branch_discriminator && firstTok) {
      branchToken = firstTok;
      const tails = s.branch_tail_slots[firstTok] ?? [];
      for (const ts of tails) {
        const tFirst = ts.options[0]?.code_token ?? "";
        if (tFirst) {
          out[ts.slot_id] = tFirst;
        }
      }
    }
  }
  for (const ps of ast.peer_slots) {
    const pFirst = ps.options[0]?.code_token ?? "";
    if (pFirst) {
      out[`peer.${ps.slot_id}`] = pFirst;
    }
  }
  if (ast.discrete_skus.length > 0 && ast.discrete_skus[0]) {
    out["sku_code"] = ast.discrete_skus[0].sku_code;
  }
  for (const ef of ast.eto_fields) {
    if (ef.allowed_values[0]) {
      out[ef.field_id] = ef.allowed_values[0];
    }
  }
  return { assignment: out, branchToken };
}

function synthesizeClientPreviewCode(
  ast: CompiledFamilyMorphologyAstDto,
  assignment: Record<string, string>,
  activeBranch: string
): string {
  const arch = ast.morphology_archetype;
  const delim = ast.slot_delimiter || "-";
  if (arch === "M2_DISCRETE_CATALOG_SKU" || arch === "M6_PARTNER_OEM_TUPLE_REF") {
    const sku = assignment["sku_code"] ?? ast.discrete_skus[0]?.sku_code ?? ast.printed_prefix_token;
    const ut = assignment["unit_tag"] ?? "";
    return ut ? `${sku}::${ut}` : sku;
  }
  if (arch === "M3_ETO_QUESTIONNAIRE_SYSTEM") {
    const pairs = ast.eto_fields.map((f) => `${f.field_id}=${assignment[f.field_id] ?? f.allowed_values[0] ?? "?"}`);
    return `ETO[${ast.printed_prefix_token}|${pairs.join(";")}]`;
  }
  if (arch === "M4_COUPLED_PEER_ASSEMBLY") {
    const hostParts = [ast.printed_prefix_token, ...ast.slots.map((s) => assignment[s.slot_id] ?? "?")];
    const peerPref = ast.peer_prefix_token ?? ast.peer_family_code ?? "PEER";
    const peerParts = [peerPref, ...ast.peer_slots.map((ps) => assignment[`peer.${ps.slot_id}`] ?? "?")];
    return `${hostParts.join(delim)}${ast.coupled_join_operator || " X "}${peerParts.join(delim)}`;
  }
  if (arch === "M5_BRANCHING_HOST_SUBGRAMMAR") {
    const parts = [ast.printed_prefix_token];
    for (const s of ast.slots) {
      const tok = s.is_branch_discriminator ? activeBranch || assignment[s.slot_id] || "?" : assignment[s.slot_id] || "?";
      parts.push(tok);
      if (s.is_branch_discriminator) {
        const tails = s.branch_tail_slots[tok] ?? [];
        for (const ts of tails) {
          parts.push(assignment[ts.slot_id] ?? ts.options[0]?.code_token ?? "?");
        }
      }
    }
    return parts.join(delim);
  }
  if (ast.slots.length === 0) {
    return ast.printed_prefix_token;
  }
  return [ast.printed_prefix_token, ...ast.slots.map((s) => assignment[s.slot_id] ?? "?")].join(delim);
}

function humanizeSliceRole(role: string, tier: string): string {
  if (role.includes("C2") || tier.includes("C2")) return "Accessory C2";
  if (role.includes("C3") || tier.includes("C3")) return "Partner OEM C3";
  if (role.includes("SUMMARY")) return "Summary C1";
  return "Primary C1";
}

export function MorphologyAndCouplingGraph(props: MorphologyAndCouplingGraphProps) {
  const {
    detail,
    workspace,
    knownFamilyCodes,
    mode = "ATLAS_5B",
    xrayEnabled,
    onToggleXray,
    onSelectFamily,
    onJumpToProvenance,
    onDecodeModelCode,
    onEvaluateOemDuty,
  } = props;

  const ast = detail.morphology_ast;
  const knownSet = useMemo(() => new Set(knownFamilyCodes.map((c) => c.toUpperCase())), [knownFamilyCodes]);

  const [activeMode, setActiveMode] = useState<MorphologyGraphModeCode>(mode);
  const [assignment, setAssignment] = useState<Record<string, string>>({});
  const [explicitKeys, setExplicitKeys] = useState<Record<string, boolean>>({});
  const [activeBranch, setActiveBranch] = useState<string>("");
  const [focusedSlotKey, setFocusedSlotKey] = useState<string | null>(null);

  // Decode / UAT compare state
  const [decodeInput, setDecodeInput] = useState<string>("");
  const [expectedUatInput, setExpectedUatInput] = useState<string>("");
  const [decodeResult, setDecodeResult] = useState<DecodeModelCodeResponseDto | null>(null);
  const [decodeBusy, setDecodeBusy] = useState<boolean>(false);

  // OEM Duty Point Evaluator state (`M6`)
  const [pressureInput, setPressureInput] = useState<string>("2.0");
  const [tempInput, setTempInput] = useState<string>("35.0");
  const [sgInput, setSgInput] = useState<string>("0.95");
  const [hazInput, setHazInput] = useState<boolean>(true);
  const [oemEvalResult, setOemEvalResult] = useState<EvaluateOemDutyResponseDto | null>(null);
  const [oemEvalBusy, setOemEvalBusy] = useState<boolean>(false);
  const [oemEvalError, setOemEvalError] = useState<string | null>(null);

  // Optional Code & State X-Ray selection
  const [xrayTarget, setXrayTarget] = useState<XrayTargetMeta | null>(null);

  useEffect(() => {
    setActiveMode(mode);
  }, [mode]);

  useEffect(() => {
    const init = buildInitialAssignment(ast);
    setAssignment(init.assignment);
    setExplicitKeys({});
    setActiveBranch(init.branchToken);
    const firstSlot =
      ast.slots[0]?.slot_id ??
      (ast.peer_slots[0] ? `peer.${ast.peer_slots[0].slot_id}` : null);
    setFocusedSlotKey(firstSlot);
    const preview = synthesizeClientPreviewCode(ast, init.assignment, init.branchToken);
    setDecodeInput(preview);
    setExpectedUatInput("");
    setDecodeResult(null);
    setOemEvalResult(null);
    setOemEvalError(null);
    setXrayTarget({
      title: `${detail.family_code} (${ast.morphology_archetype})`,
      uiComponent: "MorphologyAndCouplingGraph.tsx -> svgSubgraph + railroadSpine",
      apiRoute: `GET /api/v1/supply/compiler/families/${detail.family_code}`,
      coreFunction: "prove_morphology_bijection_gate_g2() + _bfs_connected_dependency_subgraph(max_hops=3)",
      pgStorage: `supply_compiled_family_grammars (build_id=${detail.build_id.slice(0, 8)}…, ast_sha256=${ast.ast_sha256.slice(0, 12)}…)`,
    });
  }, [detail.family_code, detail.variant_partition_key, detail.build_id, ast.ast_sha256]);

  const livePreviewCode = useMemo(
    () => synthesizeClientPreviewCode(ast, assignment, activeBranch),
    [ast, assignment, activeBranch]
  );

  // Build 3-Tense Multi-Hop Graph Layout (Past Slices -> Present 2-3 Hop Subgraph -> Future Epoch Gate)
  const graphModel = useMemo(() => {
    const focal = detail.family_code.toUpperCase();
    const rawEdges: GraphEdgeVisual[] = [];
    const seenEdge = new Set<string>();
    const realFamilyNodes = new Set<string>([focal]);
    const barrierOnlyCodes = new Set<string>();

    for (const ed of detail.dependency_edges) {
      const u = ed.from_family_code.toUpperCase();
      const v = ed.to_family_code.toUpperCase();
      realFamilyNodes.add(u);
      realFamilyNodes.add(v);
      // Collapse symmetric A->B and B->A cousin pairs into a single bidirectional edge
      const pairKey =
        ed.dependency_kind === "IBR_BOILER_COUSIN"
          ? `${[u, v].sort().join("<->")}:${ed.dependency_kind}`
          : `${u}->${v}:${ed.dependency_kind}`;
      if (seenEdge.has(pairKey)) continue;
      seenEdge.add(pairKey);
      const st = edgeVisualStyle(ed.dependency_kind);
      rawEdges.push({
        from: u,
        to: v,
        kind: ed.dependency_kind,
        rationale: ed.rationale,
        ...st,
      });
    }

    if (ast.peer_family_code) {
      const peerUp = ast.peer_family_code.toUpperCase();
      realFamilyNodes.add(peerUp);
      const pKey = `${focal}->${peerUp}:X_COUPLED_PEER`;
      if (!seenEdge.has(pKey)) {
        seenEdge.add(pKey);
        const st = edgeVisualStyle("X_COUPLED_PEER");
        rawEdges.push({
          from: focal,
          to: peerUp,
          kind: "X_COUPLED_PEER",
          rationale: `Coupled peer assembly ${focal} X ${peerUp}`,
          ...st,
        });
      }
    }

    for (const row of detail.oem_tuples) {
      for (const bc of row.barrier_couplings) {
        if (bc.coupling_disposition === "MUST_ATTACH") {
          const bCode = bc.companion_device_code.toUpperCase();
          if (!realFamilyNodes.has(bCode) && !knownSet.has(bCode)) {
            barrierOnlyCodes.add(bCode);
          }
          const bKey = `${focal}->${bCode}:MUST_ATTACH`;
          if (!seenEdge.has(bKey)) {
            seenEdge.add(bKey);
            const st = edgeVisualStyle("MUST_ATTACH");
            rawEdges.push({
              from: focal,
              to: bCode,
              kind: "MUST_ATTACH",
              rationale: `${row.oem_model_code}: ${bc.safety_rationale}`,
              ...st,
            });
          }
        }
      }
    }

    // Compute BFS hop distance & signed column (-2..+2)
    const dist = new Map<string, number>([[focal, 0]]);
    const parentOf = new Map<string, { parent: string; edge: GraphEdgeVisual }>();
    const queue: string[] = [focal];
    while (queue.length > 0) {
      const cur = queue.shift()!;
      const d = dist.get(cur) ?? 0;
      if (d >= 3) continue;
      for (const ed of rawEdges) {
        const nbr = ed.from === cur ? ed.to : ed.to === cur ? ed.from : null;
        if (nbr && !dist.has(nbr)) {
          dist.set(nbr, d + 1);
          parentOf.set(nbr, { parent: cur, edge: ed });
          queue.push(nbr);
        }
      }
    }

    const colMap = new Map<string, number>([[focal, 0]]);
    const orderedNodes = Array.from(dist.entries()).sort((a, b) => a[1] - b[1] || a[0].localeCompare(b[0]));
    for (const [node, hop] of orderedNodes) {
      if (hop === 0) continue;
      const pInfo = parentOf.get(node);
      if (hop === 1 && pInfo) {
        const isIncomingAccessory =
          (pInfo.edge.kind === "C2_ACCESSORY_TO_C1_HOST" || pInfo.edge.kind === "COUPLED_COMPANION") &&
          pInfo.edge.to === focal;
        colMap.set(node, isIncomingAccessory ? -1 : 1);
      } else if (pInfo) {
        const pCol = colMap.get(pInfo.parent) ?? 1;
        colMap.set(node, pCol < 0 ? -2 : 2);
      } else {
        colMap.set(node, 1);
      }
    }

    const colsUsed = Array.from(new Set(colMap.values())).sort((a, b) => a - b);
    const nodesByCol = new Map<number, string[]>();
    for (const c of colsUsed) {
      nodesByCol.set(c, []);
    }
    for (const [node] of orderedNodes) {
      const c = colMap.get(node) ?? 0;
      nodesByCol.get(c)?.push(node);
    }

    const slices =
      detail.source_slices && detail.source_slices.length > 0
        ? detail.source_slices.slice(0, 4)
        : ast.primary_provenance
          ? [
              {
                slice_id: "primary",
                artifact_id: ast.primary_provenance.artifact_id,
                filename: ast.primary_provenance.filename || `${detail.family_code}.pdf`,
                c_tier: detail.authority_tier,
                slice_role: detail.authority_tier,
                market_scope: "GLOBAL_ALL",
                page_number: ast.primary_provenance.page_number,
                anchor_id: ast.primary_provenance.anchor_id,
                bbox_bps: ast.primary_provenance.bbox_bps,
                unit_indices: [],
              },
            ]
          : [];

    const maxColStack = Math.max(
      slices.length,
      2,
      ...Array.from(nodesByCol.values()).map((arr) => arr.length)
    );
    const svgHeight = Math.max(228, maxColStack * 56 + 78);
    const presentLeft = 216;
    const presentRight = 704;
    const presentSpan = presentRight - presentLeft;

    const nodeCoords = new Map<string, { x: number; y: number; hop: number }>();
    colsUsed.forEach((colVal, colIdx) => {
      const cx =
        colsUsed.length === 1
          ? (presentLeft + presentRight) / 2
          : presentLeft + 54 + (colIdx * (presentSpan - 108)) / (colsUsed.length - 1);
      const list = nodesByCol.get(colVal) ?? [];
      const totalH = (list.length - 1) * 54;
      const startY = Math.max(62, (svgHeight + 22) / 2 - totalH / 2);
      list.forEach((nCode, i) => {
        nodeCoords.set(nCode, {
          x: Math.round(cx),
          y: Math.round(startY + i * 54),
          hop: dist.get(nCode) ?? 1,
        });
      });
    });

    return {
      focal,
      slices,
      edges: rawEdges,
      nodeCoords,
      barrierOnlyCodes,
      hasLeftNeighbors: colsUsed.length > 0 && (colsUsed[0] ?? 0) < 0,
      svgHeight,
      maxHop: Math.max(0, ...Array.from(dist.values())),
    };
  }, [detail, ast, knownSet]);

  // Active Railroad Slots (`M1`, `M4`, `M5`)
  const railroadChain = useMemo(() => {
    const items: Array<{
      key: string;
      slot: MorphologySlotAstDto;
      isPeer: boolean;
      isBranchDerived: boolean;
    }> = [];
    for (const s of ast.slots) {
      items.push({ key: s.slot_id, slot: s, isPeer: false, isBranchDerived: false });
      if (s.is_branch_discriminator) {
        const tok = activeBranch || assignment[s.slot_id] || s.options[0]?.code_token || "";
        const tails = s.branch_tail_slots[tok] ?? [];
        for (const ts of tails) {
          items.push({ key: ts.slot_id, slot: ts, isPeer: false, isBranchDerived: true });
        }
      }
    }
    for (const ps of ast.peer_slots) {
      items.push({ key: `peer.${ps.slot_id}`, slot: ps, isPeer: true, isBranchDerived: false });
    }
    return items;
  }, [ast, activeBranch, assignment]);

  const focusedRailItem =
    railroadChain.find((it) => it.key === focusedSlotKey) ?? railroadChain[0] ?? null;

  function classifySlotReason(key: string, chosenTok: string, chosenLabel: string, isBranchDerived: boolean): SlotReasonSource {
    if (isSpecifyToken(chosenTok, chosenLabel)) {
      return "SPECIFY_ABSTAIN";
    }
    if (explicitKeys[key]) {
      return "EXPLICIT_FACT";
    }
    if (isBranchDerived) {
      return "BRANCH_DERIVED";
    }
    return "DEFAULT_BASELINE";
  }

  function reasonPalette(src: SlotReasonSource): { bg: string; border: string; text: string; tag: string } {
    switch (src) {
      case "EXPLICIT_FACT":
        return { bg: "#EBF5FF", border: "#0071E3", text: "#005BBF", tag: "Explicit Fact" };
      case "BRANCH_DERIVED":
        return { bg: "#F5F3FF", border: "#7C3AED", text: "#6D28D9", tag: "Branch Derived" };
      case "SPECIFY_ABSTAIN":
        return { bg: "#FFFBEB", border: "#D97706", text: "#B45309", tag: "Specify / TQ" };
      default:
        return { bg: "#FFFFFF", border: "rgba(0,0,0,0.12)", text: "#1D1D1F", tag: "Default" };
    }
  }

  async function handleSelectSlotOption(slotKey: string, optToken: string, isDiscriminator: boolean, slotObj: MorphologySlotAstDto): Promise<void> {
    const nextAssign: Record<string, string> = { ...assignment, [slotKey]: optToken };
    let nextBranch = activeBranch;
    if (isDiscriminator) {
      nextBranch = optToken;
      setActiveBranch(optToken);
      const nextTails = slotObj.branch_tail_slots[optToken] ?? [];
      for (const ts of nextTails) {
        if (!nextAssign[ts.slot_id] && ts.options[0]) {
          nextAssign[ts.slot_id] = ts.options[0].code_token;
        }
      }
    }
    setAssignment(nextAssign);
    setExplicitKeys((prev) => ({ ...prev, [slotKey]: true }));
    const nextCode = synthesizeClientPreviewCode(ast, nextAssign, nextBranch);
    setDecodeInput(nextCode);

    if (xrayEnabled) {
      setXrayTarget({
        title: `Slot ${slotKey} = ${optToken}`,
        uiComponent: "MorphologyAndCouplingGraph.tsx -> handleSelectSlotOption()",
        apiRoute: `POST /api/v1/supply/compiler/families/${detail.family_code}/decode-code`,
        coreFunction: "encode_ast_assignment_to_model_code() -> parse_model_code_to_ast_assignment()",
        pgStorage: `supply_compiled_family_grammars.grammar_ast_json -> slot_id='${slotObj.slot_id}'`,
      });
    }
  }

  async function handleRunDecode(codeOverride?: string): Promise<void> {
    const targetCode = (codeOverride ?? decodeInput).trim();
    if (!targetCode) return;
    setDecodeBusy(true);
    try {
      const res = await onDecodeModelCode({
        familyCode: detail.family_code,
        partition: detail.variant_partition_key,
        modelCode: targetCode,
        expectedModelCode: activeMode === "UAT_DIFF" && expectedUatInput.trim() ? expectedUatInput.trim() : undefined,
      });
      setDecodeResult(res);
      if (res.valid && res.parsed_assignment) {
        setAssignment((prev) => ({ ...prev, ...res.parsed_assignment }));
        const disc = ast.slots.find((s) => s.is_branch_discriminator);
        if (disc && res.parsed_assignment[disc.slot_id]) {
          setActiveBranch(res.parsed_assignment[disc.slot_id]!);
        }
      }
    } finally {
      setDecodeBusy(false);
    }
  }

  async function handleRunOemEvaluate(preset?: { p: string; t: string; sg: string; haz: boolean }): Promise<void> {
    const pVal = preset ? preset.p : pressureInput;
    const tVal = preset ? preset.t : tempInput;
    const sgVal = preset ? preset.sg : sgInput;
    const hazVal = preset ? preset.haz : hazInput;
    if (preset) {
      setPressureInput(pVal);
      setTempInput(tVal);
      setSgInput(sgVal);
      setHazInput(hazVal);
    }
    setOemEvalBusy(true);
    setOemEvalError(null);
    try {
      const res = await onEvaluateOemDuty({
        familyCode: detail.family_code,
        partition: detail.variant_partition_key,
        pressureBarG: pVal,
        tempC: tVal,
        sg: sgVal,
        hazardousAreaRequired: hazVal,
      });
      setOemEvalResult(res);
    } catch (err) {
      setOemEvalError(err instanceof Error ? err.message : String(err));
    } finally {
      setOemEvalBusy(false);
    }
  }

  const openRedConflicts = detail.conflict_tickets.filter(
    (t) => t.status === "OPEN" && t.severity === "RED_BLOCKING"
  ).length;
  const focalCoords = graphModel.nodeCoords.get(graphModel.focal) ?? { x: 458, y: 120, hop: 0 };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }} data-testid="morphology-and-coupling-graph">
      {/* 1. Three-Tense Multi-Hop Physics-Typed SVG Coupling & Provenance Graph */}
      <section class="ap-card" style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: "10px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <div>
            <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
              3-Tense Provenance &amp; Multi-Hop Physical Coupling Graph
            </strong>
            <span style={{ marginLeft: "8px", fontSize: "11.5px", color: "#6E6E73" }}>
              {graphModel.nodeCoords.size} node(s) · {graphModel.maxHop > 0 ? `up to ${graphModel.maxHop}-hop closure` : "standalone family"} · click any family or [bbox]
            </span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <div class="ap-seg" style={{ padding: "2px" }}>
              {(
                [
                  { id: "ATLAS_5B" as MorphologyGraphModeCode, label: "5B Atlas" },
                  { id: "LIVE_REASONING" as MorphologyGraphModeCode, label: "Live Decode" },
                  { id: "UAT_DIFF" as MorphologyGraphModeCode, label: "UAT Compare" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  data-testid={`graph-mode-${m.id}`}
                  class={`ap-seg-btn${activeMode === m.id ? " active" : ""}`}
                  onClick={() => setActiveMode(m.id)}
                  style={{ fontSize: "11px", padding: "3px 9px" }}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              data-testid="toggle-code-xray-btn"
              class={`ap-btn ap-btn-sm ${xrayEnabled ? "ap-btn-primary" : "ap-btn-ghost"}`}
              onClick={onToggleXray}
              title="Inspect live UI component, FastAPI route, Core AST function, and PG16 table lineage"
              style={{ fontSize: "11px", padding: "4px 9px", fontFamily: "var(--ap-mono)" }}
            >
              &lt;/&gt; X-Ray {xrayEnabled ? "ON" : "OFF"}
            </button>
          </div>
        </div>

        <div
          style={{
            width: "100%",
            overflow: "hidden",
            borderRadius: "12px",
            background: "#FBFBFD",
            border: "1px solid rgba(0,0,0,0.07)",
            padding: "6px",
          }}
        >
          <svg
            viewBox={`0 0 920 ${graphModel.svgHeight}`}
            width="100%"
            style={{ display: "block", height: "auto" }}
            role="img"
            aria-label={`Three-tense provenance and coupling graph for ${detail.family_code}`}
            data-testid="multihop-coupling-svg-graph"
          >
            <defs>
              <marker id="arrow-slate" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#94A3B8" />
              </marker>
              <marker id="arrow-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#0D9488" />
              </marker>
              <marker id="arrow-indigo" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#4F46E5" />
              </marker>
              <marker id="arrow-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#D97706" />
              </marker>
              <marker id="arrow-purple" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#7C3AED" />
              </marker>
            </defs>

            {/* 3 Tense Column Headers */}
            <rect x="10" y="8" width="186" height={graphModel.svgHeight - 16} rx="10" fill="#F5F5F7" opacity="0.65" />
            <text x="20" y="26" font-size="10" font-weight="700" fill="#6E6E73" letter-spacing="0.04em">
              PAST · SOURCE SLICES [BBOX]
            </text>

            <rect x="206" y="8" width="508" height={graphModel.svgHeight - 16} rx="10" fill="#FFFFFF" stroke="rgba(0,0,0,0.06)" />
            <text x="220" y="26" font-size="10" font-weight="700" fill="#0071E3" letter-spacing="0.04em">
              PRESENT · {graphModel.maxHop >= 2 ? `${graphModel.maxHop}-HOP ` : ""}PHYSICAL ASSEMBLY &amp; COUSIN SUBGRAPH
            </text>

            <rect x="724" y="8" width="186" height={graphModel.svgHeight - 16} rx="10" fill="#F5F5F7" opacity="0.65" />
            <text x="734" y="26" font-size="10" font-weight="700" fill="#6E6E73" letter-spacing="0.04em">
              FUTURE · EPOCH &amp; SOLVER GATE
            </text>

            {/* Past Source Slice Cards & Provenance Wires */}
            {graphModel.slices.map((sl, idx) => {
              const totalH = (graphModel.slices.length - 1) * 48;
              const sy = Math.round((graphModel.svgHeight + 22) / 2 - totalH / 2 + idx * 48);
              const shortFile =
                sl.filename.length > 21 ? `${sl.filename.slice(0, 19)}…` : sl.filename || `${detail.family_code}.pdf`;
              const provObj: SpatialProvenanceRefDto = {
                artifact_id: sl.artifact_id,
                filename: sl.filename,
                page_number: sl.page_number || 1,
                anchor_id: sl.anchor_id,
                bbox_bps: sl.bbox_bps ?? { x0_bps: 0, y0_bps: 0, x1_bps: 10000, y1_bps: 10000 },
                premise_sha256: "",
              };
              const slicePathD = graphModel.hasLeftNeighbors
                ? `M 188 ${sy} C 214 40, ${focalCoords.x - 42} 40, ${focalCoords.x} ${focalCoords.y - 20}`
                : `M 188 ${sy} C 222 ${sy}, ${focalCoords.x - 84} ${focalCoords.y}, ${focalCoords.x - 52} ${focalCoords.y}`;
              return (
                <g
                  key={sl.slice_id}
                  style={{ cursor: "pointer" }}
                  onClick={() => {
                    if (xrayEnabled) {
                      setXrayTarget({
                        title: `Brochure Slice: ${sl.filename} (p.${sl.page_number})`,
                        uiComponent: "MorphologyAndCouplingGraph.tsx -> BpsCanvasViewport Quick Look",
                        apiRoute: `GET /api/v1/supply/artifacts/${sl.artifact_id ?? "lookup"}/pages?focus_page=${sl.page_number}`,
                        coreFunction: "BrochureAnchorDigestExtractorAdapter.extract_slice_domain_ir()",
                        pgStorage: "supply_source_slices + supply_extracted_slice_irs (0..10000 bps)",
                      });
                    }
                    onJumpToProvenance(provObj, `${sl.filename} [p.${sl.page_number}]`);
                  }}
                >
                  <path
                    d={slicePathD}
                    fill="none"
                    stroke="#94A3B8"
                    stroke-width="1.3"
                    stroke-dasharray="3 3"
                    marker-end="url(#arrow-slate)"
                  />
                  <rect x="18" y={sy - 19} width="170" height="38" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2" />
                  <text x="26" y={sy - 4} font-size="10" font-weight="600" fill="#1D1D1F">
                    {shortFile}
                  </text>
                  <text x="26" y={sy + 11} font-size="9" fill="#0071E3" font-weight="600">
                    {humanizeSliceRole(sl.slice_role, sl.c_tier)} · [p.{sl.page_number} bbox]
                  </text>
                </g>
              );
            })}

            {/* Present Multi-Hop Dependency & Barrier Edges */}
            {graphModel.edges.map((ed) => {
              const p1 = graphModel.nodeCoords.get(ed.from);
              const p2 = graphModel.nodeCoords.get(ed.to);
              if (!p1 || !p2) return null;
              const goRight = p2.x >= p1.x;
              const x1 = p1.x + (p1.x === p2.x ? 0 : goRight ? 50 : -50);
              const y1 = p1.y + (p1.x === p2.x ? (p2.y > p1.y ? 19 : -19) : 0);
              const x2 = p2.x + (p1.x === p2.x ? 0 : goRight ? -52 : 52);
              const y2 = p2.y + (p1.x === p2.x ? (p2.y > p1.y ? -19 : 19) : 0);
              const midX = (x1 + x2) / 2;
              const midY = (y1 + y2) / 2;
              const tightSpan = Math.abs(x2 - x1) < 120 && Math.abs(y2 - y1) < 14;
              const pillY = tightSpan ? midY - 12 : midY;
              const markerId =
                ed.kind === "C2_ACCESSORY_TO_C1_HOST"
                  ? "url(#arrow-teal)"
                  : ed.kind === "COUPLED_COMPANION"
                    ? "url(#arrow-indigo)"
                    : ed.kind === "MUST_ATTACH" || ed.kind === "X_COUPLED_PEER"
                      ? "url(#arrow-amber)"
                      : "url(#arrow-purple)";

              return (
                <g
                  key={`${ed.from}-${ed.to}-${ed.kind}`}
                  style={{ cursor: xrayEnabled ? "pointer" : "default" }}
                  onClick={() => {
                    if (xrayEnabled) {
                      setXrayTarget({
                        title: `Edge ${ed.from} -> ${ed.to} (${ed.kind})`,
                        uiComponent: "MorphologyAndCouplingGraph.tsx -> edgeVisualStyle(Q-SS-18)",
                        apiRoute: `GET /api/v1/supply/compiler/families/${detail.family_code}`,
                        coreFunction: "_expand_reverse_blast_radius() + _bfs_connected_dependency_subgraph()",
                        pgStorage: "supply_family_dependency_edges / supply_compiled_oem_barrier_couplings",
                      });
                    }
                  }}
                >
                  <title>{ed.rationale}</title>
                  <path
                    d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke={ed.stroke}
                    stroke-width="2"
                    stroke-dasharray={ed.dash || undefined}
                    marker-end={markerId}
                    marker-start={ed.bidirectional ? markerId : undefined}
                  />
                  <rect
                    x={midX - 40}
                    y={pillY - 7.5}
                    width="80"
                    height="15"
                    rx="7"
                    fill="#FFFFFF"
                    stroke={ed.stroke}
                    stroke-width="0.9"
                  />
                  <text x={midX} y={pillY + 3} text-anchor="middle" font-size="8" font-weight="700" fill={ed.stroke}>
                    {ed.badgeText}
                  </text>
                </g>
              );
            })}

            {/* Present Subgraph Family & Companion Nodes */}
            {Array.from(graphModel.nodeCoords.entries()).map(([code, pos]) => {
              const isFocal = code === graphModel.focal;
              const isBarrierOnly = !isFocal && graphModel.barrierOnlyCodes.has(code);
              const isNavigable = !isFocal && !isBarrierOnly;
              const fill = isFocal ? "#EBF5FF" : isBarrierOnly ? "#FFFBEB" : "#FFFFFF";
              const stroke = isFocal ? "#0071E3" : isBarrierOnly ? "#D97706" : "#475569";
              const labelCode = code.length > 14 ? `${code.slice(0, 13)}…` : code;
              const subCaption = isFocal
                ? ast.morphology_archetype.split("_")[0]
                : isBarrierOnly
                  ? "Safe-Area Relay"
                  : `Hop ${pos.hop} · Open ›`;

              return (
                <g
                  key={code}
                  data-testid={`graph-family-node-${code}`}
                  style={{ cursor: isNavigable || xrayEnabled ? "pointer" : "default" }}
                  onClick={() => {
                    if (xrayEnabled) {
                      setXrayTarget({
                        title: `Family Node: ${code} (Hop ${pos.hop})`,
                        uiComponent: "MorphologyAndCouplingGraph.tsx -> onSelectFamily()",
                        apiRoute: `GET /api/v1/supply/compiler/families/${code}`,
                        coreFunction: "PostgresSupplyCompilerRepositoryAdapter.get_compiled_family_detail()",
                        pgStorage: "supply_build_family_slots + supply_compiled_family_grammars",
                      });
                    }
                    if (isNavigable) {
                      onSelectFamily(code, "ROOT");
                    }
                  }}
                >
                  <rect
                    x={pos.x - 50}
                    y={pos.y - 19}
                    width="100"
                    height="38"
                    rx="10"
                    fill={fill}
                    stroke={stroke}
                    stroke-width={isFocal ? "2.2" : "1.4"}
                  />
                  <text x={pos.x} y={pos.y - 3} text-anchor="middle" font-size="10.5" font-weight="700" fill="#1D1D1F">
                    {labelCode}
                  </text>
                  <text
                    x={pos.x}
                    y={pos.y + 11}
                    text-anchor="middle"
                    font-size="8.5"
                    font-weight="600"
                    fill={isFocal ? "#0071E3" : isBarrierOnly ? "#B45309" : "#64748B"}
                  >
                    {subCaption}
                  </text>
                </g>
              );
            })}

            {/* Future Gate G2 & Epoch Promotion Nodes */}
            {(() => {
              const g2Ok = detail.gate_g2_report.passed && openRedConflicts === 0;
              const gateY = Math.round(graphModel.svgHeight / 2 - 22);
              const solverY = Math.round(graphModel.svgHeight / 2 + 34);
              return (
                <g>
                  <path
                    d={`M 714 ${gateY} L 732 ${gateY}`}
                    fill="none"
                    stroke={g2Ok ? "#16A34A" : "#DC2626"}
                    stroke-width="1.8"
                    marker-end="url(#arrow-slate)"
                  />
                  <rect
                    x="734"
                    y={gateY - 19}
                    width="166"
                    height="38"
                    rx="8"
                    fill={g2Ok ? "#E8F8EE" : "#FEF2F2"}
                    stroke={g2Ok ? "#16A34A" : "#DC2626"}
                    stroke-width="1.2"
                  />
                  <text x="743" y={gateY - 3} font-size="10" font-weight="700" fill={g2Ok ? "#15803D" : "#B91C1C"}>
                    Gate G2: {detail.gate_g2_report.passed_samples}/{detail.gate_g2_report.total_samples} {detail.gate_g2_report.passed ? "✓" : "Abstained"}
                  </text>
                  <text x="743" y={gateY + 11} font-size="9" fill="#424245">
                    {openRedConflicts > 0 ? `${openRedConflicts} Red Blocker · Clamped` : "0 Red Blockers · Ready"}
                  </text>

                  <path d={`M 817 ${gateY + 19} L 817 ${solverY - 19}`} fill="none" stroke="#94A3B8" stroke-width="1.4" marker-end="url(#arrow-slate)" />
                  <rect x="734" y={solverY - 19} width="166" height="38" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2" />
                  <text x="743" y={solverY - 3} font-size="10" font-weight="600" fill="#1D1D1F">
                    {workspace?.active_epoch_code ?? "Epoch E0 Seal (#11)"}
                  </text>
                  <text x="743" y={solverY + 11} font-size="9" fill="#6E6E73">
                    Feeds Quotes &amp; UAT Solver
                  </text>
                </g>
              );
            })()}
          </svg>
        </div>

        {/* Physical Boundary Legend (`Q-SS-18`) */}
        <div style={{ display: "flex", flexWrap: "wrap", gap: "12px", fontSize: "11px", color: "#424245", alignItems: "center" }}>
          <span style={{ fontWeight: 600, color: "#6E6E73" }}>Physical Couplings:</span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span style={{ width: "16px", borderTop: "2px dashed #0D9488", display: "inline-block" }} />
            <span>Clamp-On Non-Wetted (C2 → Host)</span>
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span style={{ width: "16px", borderTop: "2px solid #4F46E5", display: "inline-block" }} />
            <span>Wetted Process Shield</span>
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span style={{ width: "16px", borderTop: "2.5px solid #D97706", display: "inline-block" }} />
            <span>Ex-ia Barrier / ✕ Coupled Peer</span>
          </span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
            <span style={{ width: "16px", borderTop: "2px dashed #7C3AED", display: "inline-block" }} />
            <span>Statutory / Series Cousin</span>
          </span>
        </div>
      </section>

      {/* 2. Interactive Railroad & Branch-Tree Spine (`M1 / M4 / M5`) */}
      {railroadChain.length > 0 && (
        <section
          class="ap-card"
          style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
          data-testid="railroad-morphology-spine"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <div>
              <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                Interactive Ordering Railroad Spine
              </strong>
              <span style={{ marginLeft: "8px", fontSize: "11.5px", color: "#6E6E73" }}>
                {ast.morphology_archetype === "M5_BRANCHING_HOST_SUBGRAMMAR"
                  ? `Active Branch '${activeBranch}' (${railroadChain.length} active slots — collapsed from full tree)`
                  : `${railroadChain.length} ordered slots · click any station to inspect & mutate options`}
              </span>
            </div>

            {/* 4-State Reasoning Color Legend (`INV-5.4`) */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", fontSize: "10.5px" }}>
              <span style={{ padding: "2px 7px", borderRadius: "999px", background: "#EBF5FF", color: "#005BBF", fontWeight: 600 }}>
                Blue: Explicit Fact
              </span>
              <span style={{ padding: "2px 7px", borderRadius: "999px", background: "#F5F3FF", color: "#6D28D9", fontWeight: 600 }}>
                Purple: Branch Derived
              </span>
              <span style={{ padding: "2px 7px", borderRadius: "999px", background: "#F5F5F7", color: "#424245", fontWeight: 600 }}>
                Neutral: Default
              </span>
              <span style={{ padding: "2px 7px", borderRadius: "999px", background: "#FFFBEB", color: "#B45309", fontWeight: 600 }}>
                Amber: Specify / TQ
              </span>
            </div>
          </div>

          {/* Branch Discriminator Quick Selector (`M5`: e.g. `RFG` `L | M | H | V | O`) */}
          {ast.slots
            .filter((s) => s.is_branch_discriminator)
            .map((disc) => (
              <div
                key={disc.slot_id}
                data-testid="branch-discriminator-bar"
                style={{
                  display: "flex",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "6px",
                  padding: "8px 12px",
                  borderRadius: "10px",
                  background: "#F5F3FF",
                  border: "1px solid #DDD6FE",
                }}
              >
                <span style={{ fontSize: "12px", fontWeight: 600, color: "#5B21B6", marginRight: "4px" }}>
                  Branch Selector ({disc.slot_label}):
                </span>
                {disc.options.map((opt) => {
                  const isAct = (activeBranch || assignment[disc.slot_id]) === opt.code_token;
                  const tailLen = (disc.branch_tail_slots[opt.code_token] ?? []).length;
                  return (
                    <button
                      key={opt.code_token}
                      type="button"
                      data-testid={`branch-pill-${opt.code_token}`}
                      onClick={() => void handleSelectSlotOption(disc.slot_id, opt.code_token, true, disc)}
                      style={{
                        padding: "4px 10px",
                        borderRadius: "999px",
                        border: isAct ? "1.5px solid #6D28D9" : "1px solid rgba(109,40,217,0.25)",
                        background: isAct ? "#6D28D9" : "#FFFFFF",
                        color: isAct ? "#FFFFFF" : "#4C1D95",
                        fontSize: "11.5px",
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      <code>{opt.code_token}</code> · {opt.display_label.slice(0, 28)} ({tailLen} slots)
                    </button>
                  );
                })}
              </div>
            ))}

          {/* Horizontal Connected Railroad Track */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0px",
              overflowX: "auto",
              padding: "8px 4px 10px",
            }}
          >
            <div
              style={{
                padding: "8px 12px",
                borderRadius: "10px",
                background: "#1D1D1F",
                color: "#FFFFFF",
                fontFamily: "var(--ap-mono)",
                fontSize: "12.5px",
                fontWeight: 700,
                flexShrink: 0,
              }}
            >
              {ast.printed_prefix_token}
            </div>

            {railroadChain.map((item, idx) => {
              const prev = idx > 0 ? railroadChain[idx - 1] : null;
              const startsPeer = item.isPeer && (!prev || !prev.isPeer);
              const chosenTok = assignment[item.key] ?? item.slot.options[0]?.code_token ?? "?";
              const chosenOpt = item.slot.options.find((o) => o.code_token === chosenTok) ?? item.slot.options[0];
              const reason = classifySlotReason(
                item.key,
                chosenTok,
                chosenOpt?.display_label ?? "",
                item.isBranchDerived
              );
              const pal = reasonPalette(reason);
              const isFocused = focusedRailItem?.key === item.key;

              return (
                <div key={item.key} style={{ display: "inline-flex", alignItems: "center", flexShrink: 0 }}>
                  {startsPeer ? (
                    <div style={{ display: "inline-flex", alignItems: "center", margin: "0 6px", gap: "4px" }}>
                      <span style={{ width: "16px", borderTop: "2.5px solid #D97706" }} />
                      <span
                        style={{
                          padding: "3px 8px",
                          borderRadius: "999px",
                          background: "#FEF3C7",
                          color: "#B45309",
                          fontWeight: 700,
                          fontSize: "11px",
                          fontFamily: "var(--ap-mono)",
                        }}
                      >
                        {(ast.coupled_join_operator || " X ").trim()} {ast.peer_prefix_token ?? ast.peer_family_code}
                      </span>
                      <span style={{ width: "16px", borderTop: "2.5px solid #D97706" }} />
                    </div>
                  ) : (
                    <div
                      style={{
                        width: "22px",
                        borderTop: "2px solid #CBD5E1",
                        position: "relative",
                      }}
                    />
                  )}

                  <button
                    type="button"
                    data-testid={`railroad-slot-${item.key}`}
                    onClick={() => setFocusedSlotKey(item.key)}
                    style={{
                      textAlign: "left",
                      padding: "7px 11px",
                      borderRadius: "10px",
                      background: pal.bg,
                      border: isFocused ? `2px solid #0071E3` : `1.2px solid ${pal.border}`,
                      boxShadow: isFocused ? "0 2px 10px rgba(0,113,227,0.15)" : "none",
                      cursor: "pointer",
                      minWidth: "116px",
                      maxWidth: "175px",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: "6px", fontSize: "10px", color: "#6E6E73" }}>
                      <span style={{ fontFamily: "var(--ap-mono)" }}>#{item.slot.lexorank_order}</span>
                      <span style={{ color: pal.text, fontWeight: 600 }}>{pal.tag}</span>
                    </div>
                    <div
                      style={{
                        fontSize: "11.5px",
                        fontWeight: 600,
                        color: "#1D1D1F",
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        marginTop: "2px",
                      }}
                      title={item.slot.slot_label}
                    >
                      {item.slot.slot_label}
                    </div>
                    <div style={{ marginTop: "3px", display: "flex", alignItems: "center", gap: "5px" }}>
                      <code style={{ fontFamily: "var(--ap-mono)", fontSize: "12px", fontWeight: 700, color: pal.text }}>
                        {chosenTok}
                      </code>
                      <span
                        style={{
                          fontSize: "10.5px",
                          color: "#6E6E73",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {chosenOpt?.display_label ?? ""}
                      </span>
                    </div>
                  </button>
                </div>
              );
            })}
          </div>

          {/* Focused Station Option Picker Tray */}
          {focusedRailItem && (
            <div
              style={{
                padding: "12px 14px",
                borderRadius: "10px",
                background: "#FBFBFD",
                border: "1px solid rgba(0,0,0,0.07)",
                display: "flex",
                flexDirection: "column",
                gap: "8px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "6px" }}>
                <span style={{ fontSize: "12.5px", fontWeight: 600, color: "#1D1D1F" }}>
                  Station #{focusedRailItem.slot.lexorank_order} · {focusedRailItem.slot.slot_label} ({focusedRailItem.slot.options.length} printed options)
                </span>
                <span style={{ fontSize: "11px", color: "#6E6E73" }}>
                  Click an option token to update live model code · click [bbox] to verify in PDF
                </span>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                {focusedRailItem.slot.options.map((opt) => {
                  const active = (assignment[focusedRailItem.key] ?? "") === opt.code_token;
                  const isSpec = isSpecifyToken(opt.code_token, opt.display_label);
                  return (
                    <span
                      key={opt.code_token}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "5px",
                        padding: "4px 9px",
                        borderRadius: "8px",
                        background: active ? (isSpec ? "#FEF3C7" : "#EBF5FF") : "#FFFFFF",
                        border: active
                          ? `1.5px solid ${isSpec ? "#D97706" : "#0071E3"}`
                          : "1px solid rgba(0,0,0,0.10)",
                        fontSize: "11.5px",
                      }}
                    >
                      <button
                        type="button"
                        onClick={() =>
                          void handleSelectSlotOption(
                            focusedRailItem.key,
                            opt.code_token,
                            focusedRailItem.slot.is_branch_discriminator,
                            focusedRailItem.slot
                          )
                        }
                        style={{
                          border: "none",
                          background: "transparent",
                          padding: 0,
                          cursor: "pointer",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "5px",
                          color: "#1D1D1F",
                        }}
                      >
                        <code
                          style={{
                            fontFamily: "var(--ap-mono)",
                            fontWeight: 700,
                            color: isSpec ? "#B45309" : "#0071E3",
                          }}
                        >
                          {opt.code_token}
                        </code>
                        <span>{opt.display_label}</span>
                      </button>
                      {opt.provenance && (
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          onClick={() =>
                            onJumpToProvenance(
                              opt.provenance!,
                              `${focusedRailItem.slot.slot_label}: ${opt.code_token}`
                            )
                          }
                          style={{ padding: "1px 5px", fontSize: "10px", minHeight: "19px" }}
                        >
                          [p.{opt.provenance.page_number} bbox]
                        </button>
                      )}
                    </span>
                  );
                })}
              </div>
            </div>
          )}
        </section>
      )}

      {/* 3. Live "Try / Decode & OEM Duty" Reasoning Strip (`#09`-Backed) */}
      <section
        class="ap-card"
        style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: "12px" }}
        data-testid="live-reasoning-test-strip"
      >
        {detail.oem_tuples.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }} data-testid="oem-duty-tester">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <div>
                <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                  Live Partner OEM Process Duty Evaluator (Exact Decimal · 0 bar_g Law)
                </strong>
                <span style={{ marginLeft: "8px", fontSize: "11.5px", color: "#6E6E73" }}>
                  Test operating pressure, temperature, SG &amp; hazardous-area Ex constraints live
                </span>
              </div>
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  onClick={() => void handleRunOemEvaluate({ p: "0.0", t: "25.0", sg: "1.00", haz: false })}
                  style={{ fontSize: "11px" }}
                >
                  Preset: 0 bar_g Vented
                </button>
                <button
                  type="button"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  onClick={() => void handleRunOemEvaluate({ p: "2.0", t: "45.0", sg: "0.95", haz: true })}
                  style={{ fontSize: "11px" }}
                >
                  Preset: 2.0 bar_g + Ex Zone
                </button>
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: "10px", alignItems: "flex-end" }}>
              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px", color: "#424245" }}>
                <span>Pressure (bar_g)</span>
                <input
                  type="text"
                  class="ap-input"
                  data-testid="oem-test-pressure-input"
                  value={pressureInput}
                  onInput={(e) => setPressureInput((e.target as HTMLInputElement).value)}
                  style={{ width: "110px", padding: "5px 9px", fontSize: "12px", fontFamily: "var(--ap-mono)" }}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px", color: "#424245" }}>
                <span>Temp (°C)</span>
                <input
                  type="text"
                  class="ap-input"
                  data-testid="oem-test-temp-input"
                  value={tempInput}
                  onInput={(e) => setTempInput((e.target as HTMLInputElement).value)}
                  style={{ width: "100px", padding: "5px 9px", fontSize: "12px", fontFamily: "var(--ap-mono)" }}
                />
              </label>
              <label style={{ display: "flex", flexDirection: "column", gap: "3px", fontSize: "11px", color: "#424245" }}>
                <span>Specific Gravity</span>
                <input
                  type="text"
                  class="ap-input"
                  data-testid="oem-test-sg-input"
                  value={sgInput}
                  onInput={(e) => setSgInput((e.target as HTMLInputElement).value)}
                  style={{ width: "100px", padding: "5px 9px", fontSize: "12px", fontFamily: "var(--ap-mono)" }}
                />
              </label>
              <label
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "6px",
                  fontSize: "12px",
                  color: "#1D1D1F",
                  paddingBottom: "6px",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  data-testid="oem-test-haz-checkbox"
                  checked={hazInput}
                  onChange={(e) => setHazInput((e.target as HTMLInputElement).checked)}
                />
                <span>Hazardous Area (Ex Required)</span>
              </label>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="oem-evaluate-btn"
                disabled={oemEvalBusy}
                onClick={() => void handleRunOemEvaluate()}
              >
                {oemEvalBusy ? "Evaluating…" : "Evaluate OEM Duty"}
              </button>
            </div>

            {oemEvalError && (
              <div style={{ padding: "8px 12px", borderRadius: "8px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12px" }}>
                {oemEvalError}
              </div>
            )}

            {oemEvalResult && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "10px" }}>
                <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#E8F8EE", border: "1px solid #BBF7D0" }}>
                  <strong style={{ fontSize: "12px", color: "#15803D" }}>
                    Admissible OEM Models ({oemEvalResult.admissible_matches.length})
                  </strong>
                  {oemEvalResult.admissible_matches.length === 0 ? (
                    <div style={{ fontSize: "11.5px", color: "#166534", marginTop: "4px" }}>
                      0 models admissible at this process duty point.
                    </div>
                  ) : (
                    oemEvalResult.admissible_matches.map((m) => (
                      <div key={m.oem_model_code} style={{ marginTop: "6px", fontSize: "12px", color: "#14532D" }}>
                        <code style={{ fontWeight: 700 }}>{m.oem_model_code}</code>
                        {m.mandatory_companions.map((mc) => (
                          <span
                            key={mc.companion_device_code}
                            style={{
                              marginLeft: "6px",
                              padding: "2px 7px",
                              borderRadius: "999px",
                              background: "#FEF3C7",
                              color: "#B45309",
                              fontSize: "10.5px",
                              fontWeight: 700,
                            }}
                          >
                            + MUST_ATTACH: {mc.companion_device_code} ({mc.companion_display_name})
                          </span>
                        ))}
                      </div>
                    ))
                  )}
                </div>

                <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid #FECACA" }}>
                  <strong style={{ fontSize: "12px", color: "#B91C1C" }}>
                    Physics / Safety Vetoes ({oemEvalResult.rejected_candidates.length})
                  </strong>
                  {oemEvalResult.rejected_candidates.length === 0 ? (
                    <div style={{ fontSize: "11.5px", color: "#7F1D1D", marginTop: "4px" }}>0 candidates vetoed.</div>
                  ) : (
                    oemEvalResult.rejected_candidates.map((r) => (
                      <div key={r.oem_model_code} style={{ marginTop: "6px", fontSize: "11.5px", color: "#991B1B" }}>
                        <code style={{ fontWeight: 700 }}>{r.oem_model_code}</code>:{" "}
                        <span>{r.blame_codes.join(", ")}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <div>
                <strong style={{ fontSize: "14px", color: "#1D1D1F" }}>
                  Live Bijective Model-Code Builder &amp; Decoder
                </strong>
                <span style={{ marginLeft: "8px", fontSize: "11.5px", color: "#6E6E73" }}>
                  Live Code: <code style={{ fontFamily: "var(--ap-mono)", color: "#0071E3", fontWeight: 700 }}>{livePreviewCode}</code>
                </span>
              </div>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => {
                  setDecodeInput(livePreviewCode);
                  void handleRunDecode(livePreviewCode);
                }}
                style={{ fontSize: "11.5px" }}
              >
                Use Live Selection &amp; Prove Round-Trip
              </button>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
              <input
                type="text"
                class="ap-input"
                data-testid="decode-model-code-input"
                value={decodeInput}
                placeholder={`Paste or edit ${detail.family_code} model code to bijectively decode…`}
                onInput={(e) => setDecodeInput((e.target as HTMLInputElement).value)}
                style={{ flex: "1 1 280px", padding: "6px 11px", fontSize: "12.5px", fontFamily: "var(--ap-mono)" }}
              />
              {activeMode === "UAT_DIFF" && (
                <input
                  type="text"
                  class="ap-input"
                  data-testid="uat-expected-code-input"
                  value={expectedUatInput}
                  placeholder="Expected golden UAT model code…"
                  onInput={(e) => setExpectedUatInput((e.target as HTMLInputElement).value)}
                  style={{ flex: "1 1 240px", padding: "6px 11px", fontSize: "12.5px", fontFamily: "var(--ap-mono)" }}
                />
              )}
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                data-testid="decode-model-code-btn"
                disabled={decodeBusy || !decodeInput.trim()}
                onClick={() => void handleRunDecode()}
              >
                {decodeBusy ? "Decoding…" : activeMode === "UAT_DIFF" ? "Decode & Diff" : "Decode Model Code"}
              </button>
            </div>

            {decodeResult && (
              <div
                data-testid="decode-model-code-result"
                style={{
                  padding: "10px 13px",
                  borderRadius: "10px",
                  background: decodeResult.valid ? "#E8F8EE" : "#FEF2F2",
                  border: `1px solid ${decodeResult.valid ? "#BBF7D0" : "#FECACA"}`,
                  fontSize: "12px",
                }}
              >
                {decodeResult.valid ? (
                  <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                    <div style={{ color: "#15803D", fontWeight: 700 }}>
                      Bijective Parse == Re-Encode Verified ✓ · Canonical:{" "}
                      <code style={{ fontFamily: "var(--ap-mono)" }}>{decodeResult.canonical_encoded}</code>
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "5px" }}>
                      {Object.entries(decodeResult.parsed_assignment).map(([k, v]) => (
                        <span
                          key={k}
                          style={{
                            padding: "2px 7px",
                            borderRadius: "6px",
                            background: "#FFFFFF",
                            border: "1px solid rgba(0,0,0,0.08)",
                            fontSize: "11px",
                            fontFamily: "var(--ap-mono)",
                            color: "#1D1D1F",
                          }}
                        >
                          {k}=<strong>{v}</strong>
                        </span>
                      ))}
                    </div>
                    {decodeResult.slot_diffs.length > 0 && (
                      <div style={{ marginTop: "4px", display: "flex", flexWrap: "wrap", gap: "6px" }}>
                        {decodeResult.slot_diffs.map((sd) => (
                          <span
                            key={sd.slot_id}
                            style={{
                              padding: "2px 8px",
                              borderRadius: "999px",
                              background: sd.matched ? "#DCFCE7" : "#FEE2E2",
                              color: sd.matched ? "#166534" : "#991B1B",
                              fontSize: "11px",
                              fontWeight: 600,
                            }}
                          >
                            {sd.slot_label}: {sd.decoded_token} {sd.matched ? "==" : "≠"} {sd.expected_token}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div style={{ color: "#B91C1C", fontWeight: 600 }}>
                    Rejected Non-Catalog Code (Wall 3 Zero-Guess Guard): {decodeResult.error}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      {/* 4. Optional Code & State X-Ray Lineage Strip (`OFF` by default) */}
      {xrayEnabled && xrayTarget && (
        <section
          class="ap-card"
          data-testid="code-xray-inspector"
          style={{
            padding: "14px 18px",
            background: "#F8FAFC",
            border: "1px solid #CBD5E1",
            display: "flex",
            flexDirection: "column",
            gap: "6px",
            fontSize: "11.5px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ color: "#0F172A", fontFamily: "var(--ap-mono)" }}>
              &lt;/&gt; Code &amp; State X-Ray · {xrayTarget.title}
            </strong>
            <span style={{ color: "#64748B", fontSize: "11px" }}>Click any node, edge, or slot above to inspect</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "8px", color: "#334155" }}>
            <div>
              <strong>1. Preact UI:</strong> <code style={{ fontFamily: "var(--ap-mono)" }}>{xrayTarget.uiComponent}</code>
            </div>
            <div>
              <strong>2. FastAPI Route:</strong> <code style={{ fontFamily: "var(--ap-mono)" }}>{xrayTarget.apiRoute}</code>
            </div>
            <div>
              <strong>3. Pure Core:</strong> <code style={{ fontFamily: "var(--ap-mono)" }}>{xrayTarget.coreFunction}</code>
            </div>
            <div>
              <strong>4. PG16 Storage:</strong> <code style={{ fontFamily: "var(--ap-mono)" }}>{xrayTarget.pgStorage}</code>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

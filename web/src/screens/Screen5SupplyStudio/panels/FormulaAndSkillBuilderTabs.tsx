/**
 * Pure-Decimal Formula Expression & Check C11 Hoare Skill Playbook Builders (`FR-09D-02`).
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import type {
  FormulaOperatorCode,
  FormulaSiUnitSymbolCode,
  RegisterFormulaExpressionPayloadDto,
  UpsertSkillPlaybookPayloadDto,
} from "../../../types/api";

export interface FormulaAndSkillBuilderTabsProps {
  readonly mode: "FORMULA_BUILDER" | "SKILL_BUILDER";
  readonly canCurate: boolean;
  readonly availableFamilyCodes: readonly string[];
  readonly defaultFamilyCode?: string;
  readonly onRegisterFormula: (payload: RegisterFormulaExpressionPayloadDto) => Promise<void>;
  readonly onUpsertSkillPlaybook: (payload: UpsertSkillPlaybookPayloadDto) => Promise<void>;
}

const SI_UNIT_META: Record<FormulaSiUnitSymbolCode, { label: string; unitSymbol: string; exponents: number[] }> = {
  mm: { label: "Length · mm (Millimetres)", unitSymbol: "mm", exponents: [1, 0, 0, 0, 0, 0, 0] },
  bar: { label: "Pressure · bar (Gauge)", unitSymbol: "bar", exponents: [-1, 1, -2, 0, 0, 0, 0] },
  degC: { label: "Temperature · degC (°C)", unitSymbol: "degC", exponents: [0, 0, 0, 0, 1, 0, 0] },
  dimensionless: { label: "Dimensionless Ratio · 1", unitSymbol: "1", exponents: [0, 0, 0, 0, 0, 0, 0] },
};

const FORMULA_VARIABLE_OPTIONS: ReadonlyArray<{ key: string; label: string; defaultUnit: FormulaSiUnitSymbolCode }> = [
  { key: "center_to_center_mm", label: "Center-to-Center Span (cc_mm)", defaultUnit: "mm" },
  { key: "operating_pressure_bar", label: "Operating Pressure (P_op)", defaultUnit: "bar" },
  { key: "operating_temp_c", label: "Operating Temperature (T_op)", defaultUnit: "degC" },
  { key: "specific_gravity", label: "Fluid Specific Gravity (SG)", defaultUnit: "dimensionless" },
  { key: "nozzle_standoff_mm", label: "Vessel Nozzle Standoff", defaultUnit: "mm" },
];

const OPERATOR_OPTIONS: ReadonlyArray<{ code: FormulaOperatorCode; label: string }> = [
  { code: "ADD", label: "ADD (x + k)" },
  { code: "SUB", label: "SUB (x - k)" },
  { code: "MUL", label: "MUL (x × k)" },
  { code: "DIV", label: "DIV (x ÷ k · Zero-Guard Verified)" },
  { code: "CLAMP", label: "CLAMP (clamp(x, low, high))" },
  { code: "SQRT", label: "SQRT (√x · Non-Negative Domain)" },
];

const READONLY_CAPABILITY_PORTS: ReadonlyArray<{ code: string; label: string }> = [
  { code: "read_slot", label: "read_slot (Read ISA-20 Slot)" },
  { code: "lookup_material_lattice", label: "lookup_material_lattice (Wetted Alloy Lattice)" },
  { code: "evaluate_coupled_physics", label: "evaluate_coupled_physics (Buoyancy & Steam Check)" },
  { code: "check_clearance_envelope", label: "check_clearance_envelope (Mechanical Envelope)" },
];

function inferUnit(exp: number[]): FormulaSiUnitSymbolCode {
  if (exp[0] === 1 && exp[1] === 0) return "mm";
  if (exp[1] === 1) return "bar";
  if (exp[4] === 1) return "degC";
  return "dimensionless";
}

function buildFormulaAstRoot(params: {
  operator: FormulaOperatorCode;
  varKey: string;
  varExponents: number[];
  scalarConst: string;
  clampHigh: string;
}): { root: Record<string, unknown>; outputExponents: number[]; outputUnit: FormulaSiUnitSymbolCode } {
  const { operator, varKey, varExponents, scalarConst, clampHigh } = params;
  const dimless = [0, 0, 0, 0, 0, 0, 0];
  const varNode = { op: "VAR", var_key: varKey };
  if (operator === "ADD" || operator === "SUB") {
    return { root: { op: operator, children: [varNode, { op: "CONST", const_value: scalarConst, const_si_exponents: varExponents }] }, outputExponents: varExponents, outputUnit: inferUnit(varExponents) };
  }
  if (operator === "MUL" || operator === "DIV") {
    return { root: { op: operator, children: [varNode, { op: "CONST", const_value: scalarConst, const_si_exponents: dimless }] }, outputExponents: varExponents, outputUnit: inferUnit(varExponents) };
  }
  if (operator === "CLAMP") {
    return {
      root: { op: "CLAMP", children: [varNode, { op: "CONST", const_value: scalarConst, const_si_exponents: varExponents }, { op: "CONST", const_value: clampHigh, const_si_exponents: varExponents }] },
      outputExponents: varExponents,
      outputUnit: inferUnit(varExponents),
    };
  }
  return { root: { op: "SQRT", children: [varNode] }, outputExponents: dimless, outputUnit: "dimensionless" };
}

export function FormulaAndSkillBuilderTabs(props: FormulaAndSkillBuilderTabsProps) {
  const { mode, canCurate, availableFamilyCodes, defaultFamilyCode = "", onRegisterFormula, onUpsertSkillPlaybook } = props;
  const initialFam = defaultFamilyCode || availableFamilyCodes[0] || "";

  const [formulaFamily, setFormulaFamily] = useState(initialFam);
  const [formulaCode, setFormulaCode] = useState("");
  const [formulaLabel, setFormulaLabel] = useState("");
  const [formulaVarKey, setFormulaVarKey] = useState(FORMULA_VARIABLE_OPTIONS[0]?.key ?? "center_to_center_mm");
  const [formulaUnit, setFormulaUnit] = useState<FormulaSiUnitSymbolCode>("mm");
  const [formulaOperator, setFormulaOperator] = useState<FormulaOperatorCode>("ADD");
  const [formulaMinDomain, setFormulaMinDomain] = useState("100");
  const [formulaMaxDomain, setFormulaMaxDomain] = useState("6000");
  const [formulaScalarConst, setFormulaScalarConst] = useState("50");
  const [formulaClampHigh, setFormulaClampHigh] = useState("3000");
  const [formulaOutputVar, setFormulaOutputVar] = useState("derived_span_mm");
  const [formulaAnchorId, setFormulaAnchorId] = useState("");
  const [formulaBusy, setFormulaBusy] = useState(false);

  const [skillFamily, setSkillFamily] = useState(initialFam);
  const [skillGuildCell, setSkillGuildCell] = useState("BC-2");
  const [skillSlug, setSkillSlug] = useState("");
  const [skillTitle, setSkillTitle] = useState("");
  const [skillPort, setSkillPort] = useState("evaluate_coupled_physics");
  const [skillMaxCycles, setSkillMaxCycles] = useState(2);
  const [skillSummary, setSkillSummary] = useState("");
  const [skillSopSteps, setSkillSopSteps] = useState("1. Verify wetted MOC boundary.\n2. Confirm span limit.");
  const [skillAnchorId, setSkillAnchorId] = useState("");
  const [skillBusy, setSkillBusy] = useState(false);

  useEffect(() => {
    if (defaultFamilyCode) {
      setFormulaFamily(defaultFamilyCode);
      setSkillFamily(defaultFamilyCode);
    }
  }, [defaultFamilyCode]);

  async function handleSubmitFormula(): Promise<void> {
    setFormulaBusy(true);
    try {
      const effectiveUnit: FormulaSiUnitSymbolCode = formulaOperator === "SQRT" ? "dimensionless" : formulaUnit;
      const unitMeta = SI_UNIT_META[effectiveUnit];
      const built = buildFormulaAstRoot({ operator: formulaOperator, varKey: formulaVarKey, varExponents: unitMeta.exponents, scalarConst: formulaScalarConst.trim() || "1", clampHigh: formulaClampHigh.trim() || "100" });
      const outMeta = SI_UNIT_META[built.outputUnit];
      await onRegisterFormula({
        family_code: formulaFamily,
        formula_code: formulaCode.trim().toUpperCase(),
        display_label: formulaLabel.trim(),
        output_var_key: formulaOutputVar.trim() || "derived_output",
        output_unit_symbol: outMeta.unitSymbol,
        output_si_exponents: built.outputExponents,
        variables: [{ var_key: formulaVarKey, unit_symbol: unitMeta.unitSymbol, si_exponents: unitMeta.exponents, min_domain_value: formulaMinDomain.trim() || "1", max_domain_value: formulaMaxDomain.trim() || "1000" }],
        root: built.root,
        provenance_anchor_id: formulaAnchorId.trim() || "ANCHOR-STEWARD-VERIFIED",
        source_equation_excerpt: `${formulaOutputVar} = ${formulaOperator}(${formulaVarKey}, ${formulaScalarConst})`,
        witness_verified_by_human: true,
      });
    } finally {
      setFormulaBusy(false);
    }
  }

  async function handleSubmitSkill(): Promise<void> {
    setSkillBusy(true);
    try {
      await onUpsertSkillPlaybook({
        skill_slug: skillSlug.trim().toLowerCase().replace(/[^a-z0-9-]+/g, "-"),
        display_title: skillTitle.trim(),
        target_guild_cell: skillGuildCell,
        applicable_family_codes: [skillFamily],
        manifest_summary: skillSummary.trim(),
        hoare_sop_markdown: skillSopSteps.trim(),
        allowed_capability_ports: [skillPort],
        max_reasoning_cycles: Math.max(1, Math.min(3, skillMaxCycles)),
        provenance_anchor_ids: [skillAnchorId.trim() || "ANCHOR-SKILL-01"],
      });
    } finally {
      setSkillBusy(false);
    }
  }

  if (mode === "FORMULA_BUILDER") {
    return (
      <div data-testid="steward-formula-authoring-form" style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "12px" }}>
        <div style={{ fontWeight: 600, color: "#1D1D1F" }}>Pure-Decimal SI Formula Builder (AST &amp; Dimension Check)</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "8px" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
            <span style={{ color: "#6E6E73", fontSize: "11px" }}>Product Family</span>
            <select aria-label="Formula target family" class="ap-select" value={formulaFamily} onChange={(e) => setFormulaFamily((e.target as HTMLSelectElement).value)}>
              {availableFamilyCodes.map((fam) => <option key={fam} value={fam}>{fam}</option>)}
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
            <span style={{ color: "#6E6E73", fontSize: "11px" }}>Input Variable</span>
            <select
              aria-label="Formula input variable"
              data-testid="formula-variable-select"
              class="ap-select"
              value={formulaVarKey}
              onChange={(e) => {
                const nextKey = (e.target as HTMLSelectElement).value;
                setFormulaVarKey(nextKey);
                const preset = FORMULA_VARIABLE_OPTIONS.find((v) => v.key === nextKey);
                if (preset) setFormulaUnit(preset.defaultUnit);
              }}
            >
              {FORMULA_VARIABLE_OPTIONS.map((v) => <option key={v.key} value={v.key}>{v.label}</option>)}
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
            <span style={{ color: "#6E6E73", fontSize: "11px" }}>SI Unit</span>
            <select aria-label="Formula SI unit" data-testid="formula-si-unit-select" class="ap-select" value={formulaUnit} onChange={(e) => setFormulaUnit((e.target as HTMLSelectElement).value as FormulaSiUnitSymbolCode)}>
              <option value="mm">{SI_UNIT_META.mm.label}</option>
              <option value="bar">{SI_UNIT_META.bar.label}</option>
              <option value="degC">{SI_UNIT_META.degC.label}</option>
              <option value="dimensionless">{SI_UNIT_META.dimensionless.label}</option>
            </select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
            <span style={{ color: "#6E6E73", fontSize: "11px" }}>Verified Operator</span>
            <select aria-label="Formula operator" data-testid="formula-operator-select" class="ap-select" value={formulaOperator} onChange={(e) => setFormulaOperator((e.target as HTMLSelectElement).value as FormulaOperatorCode)}>
              {OPERATOR_OPTIONS.map((op) => <option key={op.code} value={op.code}>{op.label}</option>)}
            </select>
          </label>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "8px" }}>
          <input type="text" class="ap-input" placeholder="Formula Code" value={formulaCode} onInput={(e) => setFormulaCode((e.target as HTMLInputElement).value)} />
          <input type="text" class="ap-input" placeholder="Domain Min" value={formulaMinDomain} onInput={(e) => setFormulaMinDomain((e.target as HTMLInputElement).value)} />
          <input type="text" class="ap-input" placeholder="Domain Max" value={formulaMaxDomain} onInput={(e) => setFormulaMaxDomain((e.target as HTMLInputElement).value)} />
          {formulaOperator !== "SQRT" && <input type="text" class="ap-input" placeholder={formulaOperator === "CLAMP" ? "Clamp Lower" : "Constant k"} value={formulaScalarConst} onInput={(e) => setFormulaScalarConst((e.target as HTMLInputElement).value)} />}
          {formulaOperator === "CLAMP" && <input type="text" class="ap-input" placeholder="Clamp Upper" value={formulaClampHigh} onInput={(e) => setFormulaClampHigh((e.target as HTMLInputElement).value)} />}
          <input type="text" class="ap-input" placeholder="Output Var Key" value={formulaOutputVar} onInput={(e) => setFormulaOutputVar((e.target as HTMLInputElement).value)} />
          <input type="text" class="ap-input" placeholder="Brochure Anchor ID" value={formulaAnchorId} onInput={(e) => setFormulaAnchorId((e.target as HTMLInputElement).value)} />
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          <input type="text" class="ap-input" style={{ flex: "1 1 240px" }} placeholder="Plain-English formula description…" value={formulaLabel} onInput={(e) => setFormulaLabel((e.target as HTMLInputElement).value)} />
          <button type="button" data-testid="submit-steward-formula-btn" class="ap-btn ap-btn-primary ap-btn-sm" disabled={!canCurate || formulaBusy || !formulaCode.trim() || !formulaFamily} onClick={() => void handleSubmitFormula()}>
            {formulaBusy ? "Verifying SI Units…" : "Verify & Register Formula"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div data-testid="steward-skill-authoring-form" style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "12px" }}>
      <div style={{ fontWeight: 600, color: "#1D1D1F" }}>Scenario Skill Playbook Builder (Check C11 Read-Only Port &amp; Cycle Guard)</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "8px" }}>
        <select aria-label="Skill applicable family" class="ap-select" value={skillFamily} onChange={(e) => setSkillFamily((e.target as HTMLSelectElement).value)}>
          {availableFamilyCodes.map((fam) => <option key={fam} value={fam}>{fam}</option>)}
        </select>
        <select aria-label="Target guild cell" class="ap-select" value={skillGuildCell} onChange={(e) => setSkillGuildCell((e.target as HTMLSelectElement).value)}>
          <option value="BC-1B">BC-1B · Compliance &amp; Physics</option>
          <option value="BC-2">BC-2 · Engineering Configuration</option>
          <option value="BC-6">BC-6 · Technical Offer &amp; ISA-20</option>
        </select>
        <select aria-label="Allowed read-only capability port" class="ap-select" value={skillPort} onChange={(e) => setSkillPort((e.target as HTMLSelectElement).value)}>
          {READONLY_CAPABILITY_PORTS.map((pt) => <option key={pt.code} value={pt.code}>{pt.label}</option>)}
        </select>
        <select aria-label="Max CEGAR reasoning cycles" class="ap-select" value={String(skillMaxCycles)} onChange={(e) => setSkillMaxCycles(Number((e.target as HTMLSelectElement).value) || 2)}>
          <option value="1">1 Cycle</option>
          <option value="2">2 Cycles</option>
          <option value="3">3 Cycles (Ceiling)</option>
        </select>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))", gap: "8px" }}>
        <input type="text" class="ap-input" placeholder="skill-slug-id" value={skillSlug} onInput={(e) => setSkillSlug((e.target as HTMLInputElement).value)} />
        <input type="text" class="ap-input" placeholder="Display title" value={skillTitle} onInput={(e) => setSkillTitle((e.target as HTMLInputElement).value)} />
        <input type="text" class="ap-input" placeholder="Brochure anchor ID" value={skillAnchorId} onInput={(e) => setSkillAnchorId((e.target as HTMLInputElement).value)} />
      </div>
      <input type="text" class="ap-input" placeholder="Concise skill summary (<= 100 tokens)…" value={skillSummary} onInput={(e) => setSkillSummary((e.target as HTMLInputElement).value)} />
      <textarea class="ap-input" rows={3} value={skillSopSteps} onInput={(e) => setSkillSopSteps((e.target as HTMLTextAreaElement).value)} style={{ fontFamily: "var(--ap-mono)", fontSize: "11.5px" }} />
      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        <button type="button" data-testid="submit-steward-skill-btn" class="ap-btn ap-btn-primary ap-btn-sm" disabled={!canCurate || skillBusy || !skillSlug.trim() || !skillFamily} onClick={() => void handleSubmitSkill()}>
          {skillBusy ? "Verifying Check C11…" : "Verify C11 & Save Skill Playbook"}
        </button>
      </div>
    </div>
  );
}

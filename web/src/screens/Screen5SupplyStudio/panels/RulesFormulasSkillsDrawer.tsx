/**
 * Unified Stage 3 Authoring Drawer: `Rules, Formulas & Skills` (`FR-09D-02`).
 *
 * Props-only Preact leaf (`bw03`): 0 client-network imports, 0 Web Storage, 0 raw HTML (`FG-15`).
 * Unifies Sentence-Pill Rules (`RuleStudioDrawer`), Pure-Decimal Formulas, and
 * Check C11 Scenario Skill Playbooks; cleanly gated until `compiledFamilyCount > 0`.
 */

import { useState } from "preact/hooks";
import type {
  PendingOrActiveStewardOverlayDto,
  RegisterFormulaExpressionPayloadDto,
  RuleBoundaryWitnessCaseDto,
  RuleSentencePillProjectionDto,
  UpsertSkillPlaybookPayloadDto,
} from "../../../types/api";
import { FormulaAndSkillBuilderTabs } from "./FormulaAndSkillBuilderTabs";
import { RuleStudioDrawer } from "./RuleStudioDrawer";

export type UnifiedAuthoringTab = "RULES" | "FORMULAS" | "SKILLS";

export interface RulesFormulasSkillsDrawerProps {
  readonly open: boolean;
  readonly canCurate: boolean;
  readonly compiledFamilyCodes: readonly string[];
  readonly defaultFamilyCode?: string;
  readonly onClose: () => void;
  readonly onDraftRuleWithCopilot: (params: {
    familyCode: string;
    instruction: string;
  }) => Promise<{
    pill: RuleSentencePillProjectionDto;
    witnesses: RuleBoundaryWitnessCaseDto[];
  }>;
  readonly onStageRule: (params: {
    pill: RuleSentencePillProjectionDto;
    authoredViaMode: string;
    humanWitnessConfirmed: boolean;
  }) => Promise<PendingOrActiveStewardOverlayDto>;
  readonly onRegisterFormula: (payload: RegisterFormulaExpressionPayloadDto) => Promise<void>;
  readonly onUpsertSkillPlaybook: (payload: UpsertSkillPlaybookPayloadDto) => Promise<void>;
}

export function RulesFormulasSkillsDrawer(props: RulesFormulasSkillsDrawerProps) {
  const {
    open,
    canCurate,
    compiledFamilyCodes,
    defaultFamilyCode = "",
    onClose,
    onDraftRuleWithCopilot,
    onStageRule,
    onRegisterFormula,
    onUpsertSkillPlaybook,
  } = props;

  const [activeTab, setActiveTab] = useState<UnifiedAuthoringTab>("RULES");

  if (!open) {
    return null;
  }

  const hasCompiled = compiledFamilyCodes.length > 0;
  const effectiveDefault = defaultFamilyCode || compiledFamilyCodes[0] || "";

  return (
    <section
      class="ap-card"
      data-testid="rules-formulas-skills-drawer"
      style={{
        padding: "18px 20px",
        border: "1.5px solid rgba(0, 113, 227, 0.28)",
        display: "flex",
        flexDirection: "column",
        gap: "12px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "16px", fontWeight: 600 }}>
            Rules, Formulas &amp; Skills Studio
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
            Author deterministic engineering rules, SI-checked Decimal formulas, and Check C11 Guild playbooks against compiled families.
          </div>
        </div>
        <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onClose}>
          Close Studio
        </button>
      </div>

      <div class="ap-seg" style={{ alignSelf: "flex-start" }} data-testid="rules-formulas-skills-tabs">
        <button
          type="button"
          class={`ap-seg-btn${activeTab === "RULES" ? " active" : ""}`}
          data-testid="rfs-tab-rules"
          onClick={() => setActiveTab("RULES")}
        >
          Sentence-Pill Rules
        </button>
        <button
          type="button"
          class={`ap-seg-btn${activeTab === "FORMULAS" ? " active" : ""}`}
          data-testid="rfs-tab-formulas"
          onClick={() => setActiveTab("FORMULAS")}
        >
          Pure-Decimal Formulas
        </button>
        <button
          type="button"
          class={`ap-seg-btn${activeTab === "SKILLS" ? " active" : ""}`}
          data-testid="rfs-tab-skills"
          onClick={() => setActiveTab("SKILLS")}
        >
          Scenario Skill Playbooks
        </button>
      </div>

      {!hasCompiled ? (
        <div
          data-testid="rfs-empty-families-guard"
          style={{
            padding: "14px",
            borderRadius: "10px",
            background: "#FFFBEB",
            border: "1px solid #FDE68A",
            color: "#92400E",
            fontSize: "12.5px",
          }}
        >
          Compile at least one product family in Stage 2 before authoring Rules, Formulas, or Scenario Skills.
        </div>
      ) : activeTab === "RULES" ? (
        <RuleStudioDrawer
          open={true}
          canCurate={canCurate}
          defaultFamilyCode={effectiveDefault}
          onClose={onClose}
          onDraftWithCopilot={onDraftRuleWithCopilot}
          onStageRule={onStageRule}
        />
      ) : (
        <FormulaAndSkillBuilderTabs
          mode={activeTab === "FORMULAS" ? "FORMULA_BUILDER" : "SKILL_BUILDER"}
          canCurate={canCurate}
          availableFamilyCodes={compiledFamilyCodes}
          defaultFamilyCode={effectiveDefault}
          onRegisterFormula={onRegisterFormula}
          onUpsertSkillPlaybook={onUpsertSkillPlaybook}
        />
      )}
    </section>
  );
}

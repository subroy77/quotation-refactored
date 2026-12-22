/**
 * Bounded-Domain Cluster-D Supply Closure, Warm-Ring Rollback, Hoare Skill Playbooks &
 * Pure-Decimal Formula DSL API Slice (`web/src/api/closureApi.ts` — `AP-15` / `UX-04` #77).
 */

import { apiFetchJson } from "./client";
import type { components as SupplyGeneratedComponents } from "../generated/supplyApiTypes";
import type {
  AvailableVerticalPackDescriptorDto,
  PersonaLensSelection,
  RegisterFormulaExpressionPayloadDto,
  UpsertSkillPlaybookPayloadDto,
} from "../types/api";

export type RegisterFormulaExpressionResponseWire =
  SupplyGeneratedComponents["schemas"]["RegisterFormulaExpressionResponse"];
export type UpsertSkillPlaybookResponseWire =
  SupplyGeneratedComponents["schemas"]["UpsertSkillPlaybookResponse"];

export {
  fetchSupplyClosureOverview,
  fetchSupplyGovernanceProposals,
  fetchVerticalPackBindings,
  postBindVerticalPackDualKey,
  postCalibrateSupplyFinops,
  postCountersignSupplyGovernanceProposal,
  postCreateSupplyGovernanceProposal,
  postEvaluateQuoteCommitFence,
  postFinOpsEnvelopeTopUp,
  postKeyringTransition,
  postMutateSupplyEmergencyBrake,
  postRejectSupplyGovernanceProposal,
  postWarmRingRollback,
} from "./client";

interface RawAvailablePackEntry {
  readonly pack_code?: string;
  readonly vertical_slug?: string;
  readonly pack_version?: string;
  readonly pack_semver?: string;
  readonly display_name?: string;
  readonly title?: string;
  readonly jcs_sha256?: string;
  readonly pack_jcs_sha256?: string;
  readonly source_layer?: string;
}

interface RawAvailablePacksEnvelope {
  readonly packs?: readonly RawAvailablePackEntry[];
  readonly available_vertical_packs?: readonly RawAvailablePackEntry[];
}

export async function fetchAvailableVerticalPacks(
  personaLens: PersonaLensSelection
): Promise<{ readonly packs: readonly AvailableVerticalPackDescriptorDto[] }> {
  const res = await apiFetchJson<RawAvailablePacksEnvelope>(
    "/api/v1/supply/vertical-packs/available",
    { personaLens, requireAuth: true }
  );
  const rawList = res.packs ?? res.available_vertical_packs ?? [];
  const normalized: AvailableVerticalPackDescriptorDto[] = rawList
    .map((item) => {
      const code = (item.pack_code ?? item.vertical_slug ?? "").trim();
      const ver = (item.pack_version ?? item.pack_semver ?? "").trim();
      return {
        pack_code: code,
        pack_version: ver,
        vertical_slug: code,
        pack_semver: ver,
        display_name: item.display_name ?? item.title ?? code,
        title: item.title ?? item.display_name ?? code,
        jcs_sha256: item.jcs_sha256 ?? item.pack_jcs_sha256,
        source_layer: item.source_layer ?? "CONTAINER_BASE",
      };
    })
    .filter((p) => p.pack_code.length > 0 && p.pack_version.length > 0);
  return { packs: normalized };
}

export function postOnboardTenantIdentityShell(
  personaLens: PersonaLensSelection,
  params: {
    readonly tenantSlug: string;
    readonly displayName: string;
    readonly homeJurisdictionCode?: string;
    readonly defaultMarketChannelCode?: string;
    readonly corporateLetterheadTitle?: string;
    readonly lenses?: ReadonlyArray<{
      readonly channel_code: string;
      readonly display_label: string;
      readonly default_packing_spec_code: string;
      readonly default_inspection_plan_code: string;
      readonly default_warranty_months: number;
      readonly default_statutory_regime_codes: readonly string[];
      readonly is_default_channel: boolean;
    }>;
  }
): Promise<{ readonly tenant_id: string; readonly tenant_slug: string }> {
  return apiFetchJson<{ readonly tenant_id: string; readonly tenant_slug: string }>(
    "/api/v1/supply/closure/tenants/onboard",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        tenant_slug: params.tenantSlug,
        display_name: params.displayName,
        home_jurisdiction_code: params.homeJurisdictionCode ?? "IN",
        default_market_channel_code: params.defaultMarketChannelCode ?? "DOMESTIC_DEFAULT",
        corporate_letterhead_title: params.corporateLetterheadTitle ?? "",
        lenses: params.lenses ?? [],
      },
    }
  );
}

export function postRegisterVerifiedFormulaExpression(
  personaLens: PersonaLensSelection,
  payload: RegisterFormulaExpressionPayloadDto
): Promise<RegisterFormulaExpressionResponseWire> {
  return apiFetchJson<RegisterFormulaExpressionResponseWire>("/api/v1/supply/closure/formulas/register", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: payload.family_code,
      formula_code: payload.formula_code,
      display_label: payload.display_label,
      output_var_key: payload.output_var_key,
      output_unit_symbol: payload.output_unit_symbol,
      output_si_exponents: payload.output_si_exponents,
      variables: payload.variables,
      root: payload.root,
      provenance_anchor_id: payload.provenance_anchor_id,
      source_equation_excerpt: payload.source_equation_excerpt ?? "",
      witness_verified_by_human: payload.witness_verified_by_human ?? true,
    },
  });
}

export function postUpsertScenarioSkillPlaybook(
  personaLens: PersonaLensSelection,
  payload: UpsertSkillPlaybookPayloadDto
): Promise<UpsertSkillPlaybookResponseWire> {
  return apiFetchJson<UpsertSkillPlaybookResponseWire>("/api/v1/supply/closure/skills/upsert", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      skill_slug: payload.skill_slug,
      display_title: payload.display_title,
      target_guild_cell: payload.target_guild_cell,
      applicable_family_codes: payload.applicable_family_codes,
      manifest_summary: payload.manifest_summary,
      hoare_sop_markdown: payload.hoare_sop_markdown,
      allowed_capability_ports: payload.allowed_capability_ports,
      guaranteed_output_slots: payload.guaranteed_output_slots ?? [],
      invoked_child_skill_slugs: payload.invoked_child_skill_slugs ?? [],
      max_reasoning_cycles: payload.max_reasoning_cycles,
      provenance_anchor_ids: payload.provenance_anchor_ids,
    },
  });
}

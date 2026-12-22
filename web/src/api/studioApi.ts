/**
 * Bounded-Domain Supply Studio, Stationery Vault & Reference Desk API Slice
 * (`web/src/api/studioApi.ts` — `AP-15` / `AP-16`).
 */

export {
  downloadStarterTemplateFile,
  downloadStationeryPreviewArtifact,
  fetchActiveReferencePackWithEtag,
  fetchOverlayRebaseReceipts,
  fetchStationeryPreviewPageBlob,
  fetchStationeryStudioOverview,
  fetchSupplyStudioGovernanceOverview,
  postAskSupplyAdvisory,
  postBindTemplateSlot,
  postBuildReferenceSnippet,
  postCopilotDraftRulePills,
  postCountersignPendingSafetyOverlay,
  postCreateManualDraftFromReference,
  postPromoteFieldNomination,
  postRenderStationeryPreview,
  postSealThreeLaneEpoch,
  postSolveReferenceDesk,
  postStageStewardRuleOverlay,
  postSubmitCatalogFeedbackNote,
  postTriageFeedbackNote,
  postUploadCorporateTemplate,
} from "./client";

import {
  apiFetchJson,
  downloadStarterTemplateFile,
  downloadStationeryPreviewArtifact,
  fetchStationeryPreviewPageBlob,
  fetchStationeryStudioOverview,
  postBindTemplateSlot,
  postRenderStationeryPreview,
  postUploadCorporateTemplate,
} from "./client";
import type {
  AvailableVerticalPackDescriptorDto,
  NormativeFlangeDrillingDeltaRowDto,
  NormativeFluidProfileDeltaRowDto,
  NormativeMaterialDeltaRowDto,
  NormativePackDraftDto,
  NormativePtCurveDeltaRowDto,
  NormativeReferenceSheetImportResultDto,
  NormativeSymbolicProofReceiptDto,
  PersonaLensSelection,
  StationeryStudioApiActions,
} from "../types/api";

export const defaultStationeryStudioApiActions: StationeryStudioApiActions = {
  fetchOverview: fetchStationeryStudioOverview,
  uploadTemplate: postUploadCorporateTemplate,
  bindTemplateSlot: postBindTemplateSlot,
  renderPreview: postRenderStationeryPreview,
  fetchPreviewPageBlob: fetchStationeryPreviewPageBlob,
  downloadStarterTemplate: downloadStarterTemplateFile,
  downloadPreviewArtifact: downloadStationeryPreviewArtifact,
};

// =============================================================================
// FR-07: UI-Native Stratum-Beta Normative Standards Authoring Studio API Slice
// =============================================================================

interface RawNormativeAvailableEnvelope {
  readonly packs?: ReadonlyArray<{
    readonly pack_code?: string;
    readonly vertical_slug?: string;
    readonly pack_version?: string;
    readonly pack_semver?: string;
    readonly display_name?: string;
    readonly title?: string;
    readonly jcs_sha256?: string;
    readonly pack_jcs_sha256?: string;
    readonly source_layer?: string;
  }>;
  readonly available_packs?: ReadonlyArray<{
    readonly pack_code?: string;
    readonly vertical_slug?: string;
    readonly pack_version?: string;
    readonly pack_semver?: string;
    readonly display_name?: string;
    readonly title?: string;
    readonly jcs_sha256?: string;
    readonly pack_jcs_sha256?: string;
    readonly source_layer?: string;
  }>;
}

export async function fetchNormativeStudioAvailablePacks(
  personaLens: PersonaLensSelection
): Promise<{ readonly packs: readonly AvailableVerticalPackDescriptorDto[] }> {
  const res = await apiFetchJson<RawNormativeAvailableEnvelope>(
    "/api/v1/supply/compiler/safety/normative-packs/available",
    { personaLens, requireAuth: true }
  );
  const rawList = res.packs ?? res.available_packs ?? [];
  const packs: AvailableVerticalPackDescriptorDto[] = rawList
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
  return { packs };
}

export async function fetchNormativePackDrafts(
  personaLens: PersonaLensSelection,
  verticalSlug?: string
): Promise<{ readonly drafts: readonly NormativePackDraftDto[] }> {
  const qs = verticalSlug ? `?vertical_slug=${encodeURIComponent(verticalSlug)}` : "";
  const res = await apiFetchJson<{ readonly drafts?: readonly NormativePackDraftDto[] }>(
    `/api/v1/supply/compiler/safety/normative-packs/drafts${qs}`,
    { personaLens, requireAuth: true }
  );
  return { drafts: res.drafts ?? [] };
}

export interface ProveAndStageNormativePackDraftPayload {
  readonly draft_id?: string | null;
  readonly vertical_slug: string;
  readonly base_pack_semver: string;
  readonly target_pack_semver: string;
  readonly flange_drillings_delta: readonly NormativeFlangeDrillingDeltaRowDto[];
  readonly pt_curves_delta: readonly NormativePtCurveDeltaRowDto[];
  readonly fluid_profiles_delta: readonly NormativeFluidProfileDeltaRowDto[];
  readonly materials_and_corrosion_delta: {
    readonly materials: readonly NormativeMaterialDeltaRowDto[];
  };
  readonly csv_table_kind?: "FLANGES" | "PT_CURVES" | "FLUIDS" | "MATERIALS" | null;
  readonly csv_or_tsv_text?: string | null;
  readonly bibliographic_citation: string;
  readonly source_anchor_sha256?: string | null;
  readonly source_bbox_json?: {
    readonly page_number: number;
    readonly x0_bps: number;
    readonly y0_bps: number;
    readonly x1_bps: number;
    readonly y1_bps: number;
  } | null;
  readonly safety_relaxation_justification?: string | null;
}

export function postProveAndStageNormativePackDraft(
  personaLens: PersonaLensSelection,
  payload: ProveAndStageNormativePackDraftPayload
): Promise<{
  readonly draft: NormativePackDraftDto;
  readonly proof_receipt: NormativeSymbolicProofReceiptDto;
  readonly committed_wal_lsn?: string | null;
}> {
  return apiFetchJson<{
    readonly draft: NormativePackDraftDto;
    readonly proof_receipt: NormativeSymbolicProofReceiptDto;
    readonly committed_wal_lsn?: string | null;
  }>("/api/v1/supply/compiler/safety/normative-packs/drafts/prove-and-stage", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export function postImportNormativeReferenceSheet(
  personaLens: PersonaLensSelection,
  payload: {
    readonly vertical_slug: string;
    readonly table_domain: "FLANGES" | "PT_CURVES" | "FLUIDS" | "MATERIALS";
    readonly extracted_markdown_or_text: string;
    readonly bibliographic_citation: string;
    readonly page_number: number;
    readonly bbox_bps: {
      readonly x0_bps: number;
      readonly y0_bps: number;
      readonly x1_bps: number;
      readonly y1_bps: number;
    };
  }
): Promise<NormativeReferenceSheetImportResultDto> {
  return apiFetchJson<NormativeReferenceSheetImportResultDto>(
    "/api/v1/supply/compiler/safety/normative-packs/drafts/import-reference-sheet",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: payload,
    }
  );
}

export function postSealNormativePackDraft(
  personaLens: PersonaLensSelection,
  draftId: string,
  payload: {
    readonly safety_relaxation_justification?: string | null;
    readonly countersign_note?: string;
  }
): Promise<{
  readonly release_id: string;
  readonly vertical_slug: string;
  readonly pack_semver: string;
  readonly pack_jcs_sha256: string;
  readonly worm_event_id: string;
  readonly committed_wal_lsn?: string | null;
}> {
  return apiFetchJson<{
    readonly release_id: string;
    readonly vertical_slug: string;
    readonly pack_semver: string;
    readonly pack_jcs_sha256: string;
    readonly worm_event_id: string;
    readonly committed_wal_lsn?: string | null;
  }>(`/api/v1/supply/compiler/safety/normative-packs/drafts/${encodeURIComponent(draftId)}/seal`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      safety_relaxation_justification: payload.safety_relaxation_justification ?? null,
      countersign_note:
        payload.countersign_note ??
        "Distinct Safety Approver verified symbolic proof receipt and sealed Stratum-beta standards release.",
    },
  });
}


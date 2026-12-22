/**
 * Strictly Typed Demand Governance & Airlocked UAT API Client (`web/src/api/demandGovernanceApi.ts`).
 *
 * Covers canonical `/api/v1/governance/demand/*` and `/api/v1/uat/*` routes including native 2-Touch
 * DEV-55 overlay proposals (`/propose` -> `/{proposal_id}/adjudicate`) and unified safety cockpit.
 * Zero legacy secondary Bearer headers (retired in favor of server-persisted 2-Touch proposals).
 */

import { ApiHttpError, apiFetchJsonWithMeta } from "./client";
import type { ApiFetchMetaResult } from "./client";
import type { PersonaLensSelection } from "../types/api";
import type {
  CalibrationMapsListResponseDto,
  DemandControlRoomOverviewResponseDto,
  DemandFinOpsEnvelopeDto,
  DemandUatEvaluationRequestDto,
  DemandUatRunsListResponseDto,
  Dev55OverlaysListResponseDto,
  EnqueueDemandUatRunRequestDto,
  ExactBpsIsotonicCalibrationMapDto,
  FitCalibrationMapRequestDto,
  MutateKillSwitchRequestDto,
  MutateKillSwitchResponseDto,
  SafetyExceptionClass,
  UpdateFinOpsEnvelopeRequestDto,
  UpdateQosPolicyRequestDto,
} from "../types/demandGlassbox";

export interface UnifiedSafetyCockpitItemDto {
  readonly item_id: string;
  readonly domain_plane: "DEMAND" | "SUPPLY";
  readonly item_kind: string;
  readonly title: string;
  readonly priority_sort_key: number;
  readonly blocks_urgent_quote: boolean;
  readonly proposer_oid: string;
  readonly proposer_display_name: string;
  readonly is_awaiting_peer_for_self: boolean;
  readonly target_ref: string;
  readonly premise_state_sha256: string;
  readonly created_at_utc: string;
}

export interface UnifiedSafetyCockpitResponseDto {
  readonly tenant_id: string;
  readonly actionable_items: readonly UnifiedSafetyCockpitItemDto[];
  readonly awaiting_peer_items: readonly UnifiedSafetyCockpitItemDto[];
  readonly supply_brake_engaged: boolean;
  readonly safety_revocation_seq: number;
  readonly computed_at_utc: string;
}

export interface ProposeDev55OverlayRequestDto {
  readonly case_id: string;
  readonly item_tag_or_slot_key: string;
  readonly exception_class: SafetyExceptionClass;
  readonly historical_offer_defect_summary: string;
  readonly expected_safe_system_verdict: string;
  readonly buyer_clause_evidence_sha256: string;
  readonly buyer_clause_evidence_blob_uri?: string | null;
  readonly supersedes_overlay_id?: string | null;
}

export interface Dev55OverlayProposalDto {
  readonly proposal_id: string;
  readonly tenant_id: string;
  readonly case_id: string;
  readonly item_tag_or_slot_key: string;
  readonly exception_class: SafetyExceptionClass;
  readonly status: "PENDING_PEER_ADJUDICATION" | "RATIFIED_ACTIVE" | "REJECTED";
  readonly proposer_oid: string;
  readonly proposer_display_name: string;
  readonly adjudicator_oid: string | null;
  readonly created_at_utc: string;
  readonly resolved_at_utc: string | null;
}

// Route #21: GET /api/v1/governance/demand/control-room
export function fetchDemandControlRoomOverview(
  personaLens: PersonaLensSelection,
  options?: {
    readonly recentAuditLimit?: number;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<DemandControlRoomOverviewResponseDto>> {
  const qs = new URLSearchParams();
  if (options?.recentAuditLimit !== undefined) {
    qs.set(
      "recent_audit_limit",
      String(Math.max(1, Math.min(200, Math.floor(options.recentAuditLimit))))
    );
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJsonWithMeta<DemandControlRoomOverviewResponseDto>(
    `/api/v1/governance/demand/control-room${suffix}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      ifNoneMatch: options?.ifNoneMatch ?? undefined,
      signal: options?.signal,
    }
  );
}

// Route #22: POST /api/v1/governance/demand/kill-switches
export async function postMutateDemandKillSwitch(
  personaLens: PersonaLensSelection,
  payload: MutateKillSwitchRequestDto
): Promise<MutateKillSwitchResponseDto> {
  const res = await apiFetchJsonWithMeta<MutateKillSwitchResponseDto>(
    "/api/v1/governance/demand/kill-switches",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty kill-switch mutation response.");
  }
  return res.data;
}

// Route #23: PUT /api/v1/governance/demand/finops/envelopes
export async function putUpdateDemandFinOpsEnvelope(
  personaLens: PersonaLensSelection,
  payload: UpdateFinOpsEnvelopeRequestDto
): Promise<DemandFinOpsEnvelopeDto> {
  const res = await apiFetchJsonWithMeta<DemandFinOpsEnvelopeDto>(
    "/api/v1/governance/demand/finops/envelopes",
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty FinOps envelope update response.");
  }
  return res.data;
}

// Route #24: PUT /api/v1/governance/demand/qos-policy
export async function putUpdateDemandQosPolicy(
  personaLens: PersonaLensSelection,
  payload: UpdateQosPolicyRequestDto
): Promise<MutateKillSwitchResponseDto> {
  const res = await apiFetchJsonWithMeta<MutateKillSwitchResponseDto>(
    "/api/v1/governance/demand/qos-policy",
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty QoS policy update response.");
  }
  return res.data;
}

// Route #25: POST /api/v1/uat/runs
export async function postEnqueueDemandUatRun(
  personaLens: PersonaLensSelection,
  payload: EnqueueDemandUatRunRequestDto
): Promise<DemandUatEvaluationRequestDto> {
  const res = await apiFetchJsonWithMeta<DemandUatEvaluationRequestDto>("/api/v1/uat/runs", {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: payload,
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty UAT evaluation enqueue response.");
  }
  return res.data;
}

// Route #26: GET /api/v1/uat/runs
export function fetchDemandUatRuns(
  personaLens: PersonaLensSelection,
  options?: {
    readonly limit?: number;
    readonly ifNoneMatch?: string | null;
    readonly signal?: AbortSignal;
  }
): Promise<ApiFetchMetaResult<DemandUatRunsListResponseDto>> {
  const qs = new URLSearchParams();
  if (options?.limit !== undefined) {
    qs.set("limit", String(Math.max(1, Math.min(200, Math.floor(options.limit)))));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJsonWithMeta<DemandUatRunsListResponseDto>(`/api/v1/uat/runs${suffix}`, {
    method: "GET",
    personaLens,
    requireAuth: true,
    ifNoneMatch: options?.ifNoneMatch ?? undefined,
    signal: options?.signal,
  });
}

// Route #27: GET /api/v1/uat/dev55-overlays
export function fetchDev55SafetyOverlays(
  personaLens: PersonaLensSelection,
  options?: { readonly ifNoneMatch?: string | null; readonly signal?: AbortSignal }
): Promise<ApiFetchMetaResult<Dev55OverlaysListResponseDto>> {
  return apiFetchJsonWithMeta<Dev55OverlaysListResponseDto>("/api/v1/uat/dev55-overlays", {
    method: "GET",
    personaLens,
    requireAuth: true,
    ifNoneMatch: options?.ifNoneMatch ?? undefined,
    signal: options?.signal,
  });
}

// Native 2-Touch Touch-1: POST /api/v1/uat/dev55-overlays/propose
export async function postProposeDev55Overlay(
  personaLens: PersonaLensSelection,
  payload: ProposeDev55OverlayRequestDto
): Promise<Dev55OverlayProposalDto> {
  const res = await apiFetchJsonWithMeta<Dev55OverlayProposalDto>(
    "/api/v1/uat/dev55-overlays/propose",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "uat:propose-dev55-overlay",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty DEV-55 overlay proposal response.");
  }
  return res.data;
}

// Native 2-Touch Touch-2: POST /api/v1/uat/dev55-overlays/{proposal_id}/adjudicate
export async function postAdjudicateDev55OverlayProposal(
  personaLens: PersonaLensSelection,
  proposalId: string,
  payload: { readonly decision: "RATIFY_ACTIVE" | "REJECT"; readonly adjudication_note?: string }
): Promise<Dev55OverlayProposalDto> {
  const res = await apiFetchJsonWithMeta<Dev55OverlayProposalDto>(
    `/api/v1/uat/dev55-overlays/${encodeURIComponent(proposalId)}/adjudicate`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: {
        decision: payload.decision,
        adjudication_note: payload.adjudication_note ?? "",
      },
      uiActionId: "uat:adjudicate-dev55-overlay",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty DEV-55 overlay adjudication response.");
  }
  return res.data;
}

// Unified Cross-Plane Safety Cockpit: GET /api/v1/governance/demand/safety-cockpit
export async function fetchUnifiedSafetyCockpit(
  personaLens: PersonaLensSelection
): Promise<UnifiedSafetyCockpitResponseDto> {
  const res = await apiFetchJsonWithMeta<UnifiedSafetyCockpitResponseDto>(
    "/api/v1/governance/demand/safety-cockpit",
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "governance:safety-cockpit",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty safety cockpit response.");
  }
  return res.data;
}

// Route #29: GET /api/v1/uat/calibration-maps
export function fetchDemandCalibrationMaps(
  personaLens: PersonaLensSelection,
  options?: { readonly ifNoneMatch?: string | null; readonly signal?: AbortSignal }
): Promise<ApiFetchMetaResult<CalibrationMapsListResponseDto>> {
  return apiFetchJsonWithMeta<CalibrationMapsListResponseDto>("/api/v1/uat/calibration-maps", {
    method: "GET",
    personaLens,
    requireAuth: true,
    ifNoneMatch: options?.ifNoneMatch ?? undefined,
    signal: options?.signal,
  });
}

// Route #30: POST /api/v1/uat/calibration-maps/fit
export async function postFitCalibrationMap(
  personaLens: PersonaLensSelection,
  payload: FitCalibrationMapRequestDto
): Promise<ExactBpsIsotonicCalibrationMapDto> {
  const res = await apiFetchJsonWithMeta<ExactBpsIsotonicCalibrationMapDto>(
    "/api/v1/uat/calibration-maps/fit",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty PAVA calibration map response.");
  }
  return res.data;
}

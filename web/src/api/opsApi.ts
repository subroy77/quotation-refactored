/**
 * Strictly Typed Platform Ops & Dual-Lock Workflow Trace X-Ray API Client (`web/src/api/opsApi.ts`).
 *
 * Covers all `28` canonical `/api/v1/ops/*` endpoints (`21` Platform Ops + `7` Telemetry/Trace X-Ray).
 * Bound 1:1 to machine-generated `web/src/generated/opsApiTypes.ts` (`INV-EP-06B` wire lockstep,
 * `0` untyped `Record<string, unknown>` maps).
 */

import { ApiHttpError, apiFetchJsonWithMeta, apiFetchRaw } from "./client";
import { acquireInMemoryDelegatedGraphToken } from "../auth/pkceOidcClient";
import type { components } from "../generated/opsApiTypes";
import type {
  DirectoryUserCandidateDto,
  PersonaLensSelection,
  SystemRoleCode,
  TenantAccessRosterOverviewDto,
  TenantUserAccessProposalDto,
  TenantUserRoleBindingDto,
  TwoKeyPeerSignerIdentityDto,
} from "../types/api";

type OpsSchemas = components["schemas"];

export type OpsPulseSummaryDto = OpsSchemas["OpsPulseSummaryWire"];
export type SyncDaemonRecordDto = OpsSchemas["SyncDaemonRecordWire"];
export type SyncDaemonRunDto = OpsSchemas["SyncDaemonRunWire"];
export type SyncDaemonDeadLetterDto = OpsSchemas["SyncDaemonDeadLetterWire"];
export type QueueRoutingPolicyDto = OpsSchemas["QueueRoutingPolicyWire"];
export type EngineerRosterEntryDto = OpsSchemas["EngineerRosterEntryWire"];
export type Wall4BudgetPartitionDto = OpsSchemas["Wall4BudgetPartitionWire"];
export type CaseFinOpsExtensionDto = OpsSchemas["CaseFinOpsExtensionWire"];
export type CaseFinOpsExtensionRequestDto = OpsSchemas["CaseFinOpsExtensionRequestWire"];
export type LegalHoldLedgerDto = OpsSchemas["LegalHoldLedgerResponse"];
export type LegalHoldAuditPacketDto = OpsSchemas["LegalHoldAuditPacketWire"];
export type LegalHoldAuditPacketResponseDto = OpsSchemas["LegalHoldAuditPacketResponse"];
export type OfflineVerifyLedgerDto = OpsSchemas["OfflineVerifyLedgerResponse"];
export type DiagnosticsAuditStripDto = OpsSchemas["DiagnosticsAuditStripResponse"];
export type TraceDetailControlDto = OpsSchemas["TraceRuntimeControlWire"];
export type WorkflowTraceListItemDto = OpsSchemas["TraceSummaryRowWire"];
export type WorkflowSpanDto = OpsSchemas["WorkflowSpanWire"];
export type MutationDiffDto = OpsSchemas["MutationDiffWire"];
export type CognitiveWitnessDto = OpsSchemas["CognitiveWitnessWire"];
export type RagCandidateTraceItemDto = OpsSchemas["RagCandidateTraceItemWire"];
export type TraceWormLinkDto = OpsSchemas["TraceWormLinkWire"];
export type WormGovernancePinDto = OpsSchemas["WormGovernancePinWire"];
export type WorkflowTraceDetailDto = OpsSchemas["TraceDetailResponse"];
export type RawPromptRevealDto = OpsSchemas["RawPromptRevealResponse"];
export type EvalCaseCaptureDto = OpsSchemas["EvalCaseCaptureWire"];
export type DiagnosticsRcFindingDto = OpsSchemas["DiagnosticsRcFindingWire"];

export type RegisterSyncDaemonRequestDto = OpsSchemas["RegisterSyncDaemonRequest"];
export type UpdateQueueRoutingPolicyRequestDto = OpsSchemas["UpdateQueueRoutingPolicyRequest"];
export type UpsertEngineerRosterEntryRequestDto = OpsSchemas["UpsertEngineerRosterEntryRequest"];
export type UpdateWall4BudgetPartitionRequestDto = OpsSchemas["UpdateWall4BudgetPartitionRequest"];
export type ExtendCaseFinOpsCapRequestDto = OpsSchemas["ExtendCaseFinOpsCapRequest"];
export type UpdateTraceDetailLevelRequestDto = OpsSchemas["UpdateTraceDetailLevelRequest"];
export type RawPromptRevealRequestDto = OpsSchemas["RawPromptRevealRequest"];
export type CaptureEvalCaseRequestDto = OpsSchemas["CaptureEvalCaseRequest"];
export type ProposeRcFindingRequestDto = OpsSchemas["ProposeRcFindingRequest"];

// 1. GET /api/v1/ops/pulse-summary
export async function fetchOpsPulseSummary(
  personaLens: PersonaLensSelection
): Promise<OpsSchemas["OpsPulseSummaryResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["OpsPulseSummaryResponse"]>(
    "/api/v1/ops/pulse-summary",
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:pulse-summary" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty ops pulse summary response.");
  }
  return res.data;
}

// 2. GET /api/v1/ops/sync-daemons
export async function fetchSyncDaemons(
  personaLens: PersonaLensSelection,
  syncMode?: string
): Promise<{ readonly daemons: readonly SyncDaemonRecordDto[] }> {
  const qs = syncMode ? `?sync_mode=${encodeURIComponent(syncMode)}` : "";
  const res = await apiFetchJsonWithMeta<OpsSchemas["OpsSyncDaemonListResponse"]>(
    `/api/v1/ops/sync-daemons${qs}`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:list-sync-daemons" }
  );
  return { daemons: res.data?.daemons ?? [] };
}

// 3. POST /api/v1/ops/sync-daemons
export async function postRegisterSyncDaemon(
  personaLens: PersonaLensSelection,
  payload: {
    readonly daemon_name: string;
    readonly sync_mode: "DEMAND_INTAKE" | "SUPPLY_SYNC";
    readonly entra_app_client_id: string;
    readonly entra_service_principal_oid: string;
    readonly cert_thumbprint_sha256: string;
    readonly watched_root_label: string;
    readonly max_files_per_hour?: number;
  }
): Promise<OpsSchemas["RegisterSyncDaemonResponse"]> {
  const body: RegisterSyncDaemonRequestDto = {
    daemon_name: payload.daemon_name,
    sync_mode: payload.sync_mode,
    entra_app_client_id: payload.entra_app_client_id,
    entra_service_principal_oid: payload.entra_service_principal_oid,
    cert_thumbprint_sha256: payload.cert_thumbprint_sha256,
    watched_root_label: payload.watched_root_label,
    max_files_per_hour: payload.max_files_per_hour ?? 500,
  };
  const res = await apiFetchJsonWithMeta<OpsSchemas["RegisterSyncDaemonResponse"]>(
    "/api/v1/ops/sync-daemons",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:register-sync-daemon",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty daemon registration response.");
  }
  return res.data;
}

// 4. POST /api/v1/ops/sync-daemons/{daemon_id}/status
export async function postMutateSyncDaemonStatus(
  personaLens: PersonaLensSelection,
  daemonId: string,
  payload: OpsSchemas["MutateSyncDaemonStatusRequest"]
): Promise<OpsSchemas["MutateSyncDaemonStatusResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["MutateSyncDaemonStatusResponse"]>(
    `/api/v1/ops/sync-daemons/${encodeURIComponent(daemonId)}/status`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "ops:mutate-sync-daemon-status",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty daemon status mutation response.");
  }
  return res.data;
}

// 5. POST /api/v1/ops/sync-daemons/{daemon_id}/revoke
export async function postRevokeSyncDaemon(
  personaLens: PersonaLensSelection,
  daemonId: string,
  reason: string
): Promise<OpsSchemas["MutateSyncDaemonStatusResponse"]> {
  const body: OpsSchemas["RevokeSyncDaemonRequest"] = { reason };
  const res = await apiFetchJsonWithMeta<OpsSchemas["MutateSyncDaemonStatusResponse"]>(
    `/api/v1/ops/sync-daemons/${encodeURIComponent(daemonId)}/revoke`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:revoke-sync-daemon",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty daemon revocation response.");
  }
  return res.data;
}

// 6. GET /api/v1/ops/sync-daemons/cli-kit (ZIP download via apiFetchRaw)
export async function downloadSyncDaemonCliKit(
  personaLens: PersonaLensSelection
): Promise<{ readonly blob: Blob; readonly filename: string }> {
  const resp = await apiFetchRaw("/api/v1/ops/sync-daemons/cli-kit", {
    method: "GET",
    personaLens,
    requireAuth: true,
    accept: "application/zip",
    uiActionId: "ops:download-sync-cli-kit",
  });
  const blob = await resp.blob();
  const disp = resp.headers.get("Content-Disposition") ?? "";
  const m = /filename="?([^";]+)"?/i.exec(disp);
  return { blob, filename: m?.[1]?.trim() || "platform-sync-cli-kit.zip" };
}

// 7. GET /api/v1/ops/sync-daemons/{daemon_id}/runs
export async function fetchSyncDaemonRuns(
  personaLens: PersonaLensSelection,
  daemonId: string,
  limit = 50
): Promise<{ readonly daemon_id: string; readonly runs: readonly SyncDaemonRunDto[] }> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["SyncDaemonRunsResponse"]>(
    `/api/v1/ops/sync-daemons/${encodeURIComponent(daemonId)}/runs?limit=${limit}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "ops:list-sync-daemon-runs",
    }
  );
  return { daemon_id: res.data?.daemon_id ?? daemonId, runs: res.data?.runs ?? [] };
}

// 8. GET /api/v1/ops/sync-daemons/dead-letters
export async function fetchSyncDaemonDeadLetters(
  personaLens: PersonaLensSelection,
  daemonId?: string,
  limit = 50
): Promise<{ readonly dead_letters: readonly SyncDaemonDeadLetterDto[] }> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (daemonId) {
    qs.set("daemon_id", daemonId);
  }
  const res = await apiFetchJsonWithMeta<OpsSchemas["SyncDaemonDeadLettersResponse"]>(
    `/api/v1/ops/sync-daemons/dead-letters?${qs.toString()}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "ops:list-sync-dead-letters",
    }
  );
  return { dead_letters: res.data?.dead_letters ?? [] };
}

// 9. POST /api/v1/ops/sync-daemons/dead-letters/{dead_letter_id}/resolve
export async function postResolveSyncDaemonDeadLetter(
  personaLens: PersonaLensSelection,
  deadLetterId: string,
  payload: { readonly resolution_action: "RETRIED" | "DISMISSED"; readonly note: string }
): Promise<OpsSchemas["ResolveSyncDaemonDeadLetterResponse"]> {
  const body: OpsSchemas["ResolveSyncDaemonDeadLetterRequest"] = {
    resolution_action: payload.resolution_action,
    note: payload.note,
  };
  const res = await apiFetchJsonWithMeta<OpsSchemas["ResolveSyncDaemonDeadLetterResponse"]>(
    `/api/v1/ops/sync-daemons/dead-letters/${encodeURIComponent(deadLetterId)}/resolve`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:resolve-sync-dead-letter",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty dead-letter resolve response.");
  }
  return res.data;
}

// 10. GET /api/v1/ops/routing/policy
export async function fetchQueueRoutingPolicy(
  personaLens: PersonaLensSelection
): Promise<OpsSchemas["QueueRoutingPolicyResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["QueueRoutingPolicyResponse"]>(
    "/api/v1/ops/routing/policy",
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:get-routing-policy" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty routing policy response.");
  }
  return res.data;
}

// 11. PUT /api/v1/ops/routing/policy
export async function putQueueRoutingPolicy(
  personaLens: PersonaLensSelection,
  payload: UpdateQueueRoutingPolicyRequestDto
): Promise<OpsSchemas["QueueRoutingPolicyResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["QueueRoutingPolicyResponse"]>(
    "/api/v1/ops/routing/policy",
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "ops:update-routing-policy",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty routing policy update response.");
  }
  return res.data;
}

// 12. GET /api/v1/ops/routing/roster
export async function fetchEngineerRoutingRoster(
  personaLens: PersonaLensSelection
): Promise<{ readonly roster: readonly EngineerRosterEntryDto[] }> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["EngineerRoutingRosterResponse"]>(
    "/api/v1/ops/routing/roster",
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:list-engineer-roster" }
  );
  return { roster: res.data?.roster ?? [] };
}

// 13. PUT /api/v1/ops/routing/roster/{engineer_oid}
export async function putEngineerRosterEntry(
  personaLens: PersonaLensSelection,
  engineerOid: string,
  payload: {
    readonly engineer_display_name: string;
    readonly is_senior_reviewer: boolean;
    readonly is_available: boolean;
    readonly max_wip_cap: number;
    readonly specialties: readonly string[];
  }
): Promise<OpsSchemas["UpsertEngineerRosterEntryResponse"]> {
  const body: UpsertEngineerRosterEntryRequestDto = {
    engineer_display_name: payload.engineer_display_name,
    is_senior_reviewer: payload.is_senior_reviewer,
    is_available: payload.is_available,
    max_wip_cap: payload.max_wip_cap,
    specialties: [...payload.specialties],
  };
  const res = await apiFetchJsonWithMeta<OpsSchemas["UpsertEngineerRosterEntryResponse"]>(
    `/api/v1/ops/routing/roster/${encodeURIComponent(engineerOid)}`,
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:upsert-engineer-roster",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty roster upsert response.");
  }
  return res.data;
}

// 14. GET /api/v1/ops/finops/wall4-partition
export async function fetchWall4BudgetPartition(
  personaLens: PersonaLensSelection
): Promise<OpsSchemas["Wall4BudgetPartitionResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["Wall4BudgetPartitionResponse"]>(
    "/api/v1/ops/finops/wall4-partition",
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:get-wall4-partition" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty Wall-4 partition response.");
  }
  return res.data;
}

// 15. PUT /api/v1/ops/finops/wall4-partition
export async function putWall4BudgetPartition(
  personaLens: PersonaLensSelection,
  payload: UpdateWall4BudgetPartitionRequestDto
): Promise<OpsSchemas["Wall4BudgetPartitionResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["Wall4BudgetPartitionResponse"]>(
    "/api/v1/ops/finops/wall4-partition",
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "ops:update-wall4-partition",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty Wall-4 partition update response.");
  }
  return res.data;
}

// 16. GET /api/v1/ops/finops/case-extensions
export async function fetchCaseFinOpsExtensions(
  personaLens: PersonaLensSelection,
  limit = 50
): Promise<{
  readonly extensions: readonly CaseFinOpsExtensionDto[];
  readonly requests: readonly CaseFinOpsExtensionRequestDto[];
}> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["CaseFinOpsExtensionsResponse"]>(
    `/api/v1/ops/finops/case-extensions?limit=${limit}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "ops:list-case-extensions",
    }
  );
  return {
    extensions: res.data?.extensions ?? [],
    requests: res.data?.requests ?? [],
  };
}

// 17. POST /api/v1/ops/finops/cases/{case_uuid}/extend-cap
export async function postExtendCaseFinOpsCap(
  personaLens: PersonaLensSelection,
  caseUuid: string,
  payload: ExtendCaseFinOpsCapRequestDto
): Promise<OpsSchemas["ExtendCaseFinOpsCapResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["ExtendCaseFinOpsCapResponse"]>(
    `/api/v1/ops/finops/cases/${encodeURIComponent(caseUuid)}/extend-cap`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "ops:extend-case-cap",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty case cap extension response.");
  }
  return res.data;
}

// 18. GET /api/v1/ops/legal-hold/ledger
export async function fetchLegalHoldLedger(
  personaLens: PersonaLensSelection,
  limit = 50
): Promise<LegalHoldLedgerDto> {
  const res = await apiFetchJsonWithMeta<LegalHoldLedgerDto>(
    `/api/v1/ops/legal-hold/ledger?limit=${limit}`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:get-legal-hold-ledger" }
  );
  return (
    res.data ?? {
      retention_years: 3,
      chain_valid: false,
      checked_row_count: 0,
      head_chain_sha256: "",
      pins: [],
    }
  );
}

// 19. POST /api/v1/ops/legal-hold/offline-verify
export async function postLegalHoldOfflineVerify(
  personaLens: PersonaLensSelection,
  limit = 100
): Promise<OfflineVerifyLedgerDto> {
  const body: OpsSchemas["OfflineVerifyLedgerRequest"] = { limit };
  const res = await apiFetchJsonWithMeta<OfflineVerifyLedgerDto>(
    "/api/v1/ops/legal-hold/offline-verify",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:legal-hold-offline-verify",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty offline verify response.");
  }
  return res.data;
}

// 20. GET /api/v1/ops/legal-hold/audit-packet/{snapshot_id}
export async function fetchLegalHoldAuditPacket(
  personaLens: PersonaLensSelection,
  snapshotId: string
): Promise<LegalHoldAuditPacketResponseDto> {
  const res = await apiFetchJsonWithMeta<LegalHoldAuditPacketResponseDto>(
    `/api/v1/ops/legal-hold/audit-packet/${encodeURIComponent(snapshotId)}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "ops:get-legal-hold-audit-packet",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty audit packet response.");
  }
  return res.data;
}

// 21. GET /api/v1/ops/diagnostics-audit
export async function fetchDiagnosticsAuditStrip(
  personaLens: PersonaLensSelection,
  limit = 50
): Promise<DiagnosticsAuditStripDto> {
  const res = await apiFetchJsonWithMeta<DiagnosticsAuditStripDto>(
    `/api/v1/ops/diagnostics-audit?limit=${limit}`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:diagnostics-audit" }
  );
  return (
    res.data ?? {
      raw_prompt_exposure_events: [],
      trace_detail_level_changes: [],
      eval_captures_count: 0,
    }
  );
}

// 22. GET /api/v1/ops/telemetry/trace-detail-level
export async function fetchTraceDetailLevel(
  personaLens: PersonaLensSelection
): Promise<OpsSchemas["TraceDetailLevelResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["TraceDetailLevelResponse"]>(
    "/api/v1/ops/telemetry/trace-detail-level",
    { method: "GET", personaLens, requireAuth: true, uiActionId: "ops:get-trace-detail-level" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty trace detail level response.");
  }
  return res.data;
}

// 23. PUT /api/v1/ops/telemetry/trace-detail-level
export async function putTraceDetailLevel(
  personaLens: PersonaLensSelection,
  payload: UpdateTraceDetailLevelRequestDto
): Promise<OpsSchemas["TraceDetailLevelResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["TraceDetailLevelResponse"]>(
    "/api/v1/ops/telemetry/trace-detail-level",
    {
      method: "PUT",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "ops:update-trace-detail-level",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty trace detail level update response.");
  }
  return res.data;
}

// 24. GET /api/v1/ops/traces
export async function fetchWorkflowTraces(
  personaLens: PersonaLensSelection,
  options?: {
    readonly limit?: number;
    readonly offset?: number;
    readonly status?: string;
    readonly uiAction?: string;
    readonly traceIdPrefix?: string;
    readonly errorOnly?: boolean;
  }
): Promise<{ readonly total_count: number; readonly traces: readonly WorkflowTraceListItemDto[] }> {
  const qs = new URLSearchParams();
  if (options?.limit !== undefined) qs.set("limit", String(options.limit));
  if (options?.offset !== undefined) qs.set("offset", String(options.offset));
  if (options?.status) qs.set("status", options.status);
  if (options?.uiAction) qs.set("ui_action", options.uiAction);
  if (options?.traceIdPrefix) qs.set("trace_id_prefix", options.traceIdPrefix);
  if (options?.errorOnly) qs.set("error_only", "true");
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiFetchJsonWithMeta<OpsSchemas["TracesListResponse"]>(
    `/api/v1/ops/traces${suffix}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "xray:list-traces",
    }
  );
  return {
    total_count: res.data?.total_count ?? 0,
    traces: res.data?.traces ?? [],
  };
}

// 25. GET /api/v1/ops/traces/{trace_id}
export async function fetchWorkflowTraceDetail(
  personaLens: PersonaLensSelection,
  traceId: string
): Promise<WorkflowTraceDetailDto> {
  const res = await apiFetchJsonWithMeta<WorkflowTraceDetailDto>(
    `/api/v1/ops/traces/${encodeURIComponent(traceId)}`,
    { method: "GET", personaLens, requireAuth: true, uiActionId: "xray:get-trace-detail" }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty trace detail response.");
  }
  return res.data;
}

// 26. POST /api/v1/ops/traces/{trace_id}/raw-prompt-reveal
export async function postRevealTraceRawPrompt(
  personaLens: PersonaLensSelection,
  traceId: string,
  payload: RawPromptRevealRequestDto
): Promise<RawPromptRevealDto> {
  const res = await apiFetchJsonWithMeta<RawPromptRevealDto>(
    `/api/v1/ops/traces/${encodeURIComponent(traceId)}/raw-prompt-reveal`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "xray:raw-prompt-reveal",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty raw prompt reveal response.");
  }
  return res.data;
}

// 27. POST /api/v1/ops/traces/{trace_id}/capture-eval-case
export async function postCaptureTraceEvalCase(
  personaLens: PersonaLensSelection,
  traceId: string,
  payload: {
    readonly root_cause_category: string;
    readonly target_eval_corpus?: string;
    readonly expected_behavior_json?: string;
    readonly operator_notes: string;
    readonly cartridge_epoch_sha?: string | null;
    readonly sanitized_fixture_blob_uri?: string | null;
    readonly title?: string | null;
  }
): Promise<OpsSchemas["CaptureEvalCaseResponse"]> {
  const body: CaptureEvalCaseRequestDto = {
    root_cause_category: payload.root_cause_category,
    target_eval_corpus: payload.target_eval_corpus ?? "DEV_SANDBOX_REGRESSION",
    expected_behavior_json: payload.expected_behavior_json ?? "{}",
    operator_notes: payload.operator_notes,
    cartridge_epoch_sha: payload.cartridge_epoch_sha ?? null,
    sanitized_fixture_blob_uri: payload.sanitized_fixture_blob_uri ?? null,
    title: payload.title ?? null,
  };
  const res = await apiFetchJsonWithMeta<OpsSchemas["CaptureEvalCaseResponse"]>(
    `/api/v1/ops/traces/${encodeURIComponent(traceId)}/capture-eval-case`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "xray:capture-eval-case",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty eval capture response.");
  }
  return res.data;
}

// 28. POST /api/v1/ops/traces/{trace_id}/propose-rc-finding
export async function postProposeTraceRcFinding(
  personaLens: PersonaLensSelection,
  traceId: string,
  payload: ProposeRcFindingRequestDto
): Promise<OpsSchemas["ProposeRcFindingResponse"]> {
  const res = await apiFetchJsonWithMeta<OpsSchemas["ProposeRcFindingResponse"]>(
    `/api/v1/ops/traces/${encodeURIComponent(traceId)}/propose-rc-finding`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body: payload,
      uiActionId: "xray:propose-rc-finding",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty RC finding proposal response.");
  }
  return res.data;
}

// =============================================================================
// FR-01: Self-Service Corporate Directory Discovery & Tenant User Access Routes
// =============================================================================

interface DirectorySearchWireEnvelope {
  readonly candidates?: readonly DirectoryUserCandidateDto[];
  readonly users?: readonly DirectoryUserCandidateDto[];
  readonly results?: readonly DirectoryUserCandidateDto[];
}

// 29. GET /api/v1/ops/users/directory-search?q=<prefix>
export const MS_GRAPH_DELEGATED_TOKEN_HEADER = "X-Ms-Graph-Delegated-Token";

export async function fetchCorporateDirectoryUsers(
  personaLens: PersonaLensSelection,
  queryPrefix = "",
  limit = 25
): Promise<{ readonly candidates: readonly DirectoryUserCandidateDto[] }> {
  const qs = new URLSearchParams({
    limit: String(Math.min(25, Math.max(1, limit))),
  });
  const cleaned = queryPrefix.trim();
  if (cleaned.length > 0) {
    qs.set("q", cleaned);
  }
  const delegatedGraphToken = await acquireInMemoryDelegatedGraphToken();
  const res = await apiFetchJsonWithMeta<DirectorySearchWireEnvelope>(
    `/api/v1/ops/users/directory-search?${qs.toString()}`,
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      extraHeaders: delegatedGraphToken
        ? { [MS_GRAPH_DELEGATED_TOKEN_HEADER]: delegatedGraphToken }
        : undefined,
      uiActionId: "ops:directory-search",
    }
  );
  const candidates =
    res.data?.candidates ?? res.data?.users ?? res.data?.results ?? [];
  return { candidates };
}

interface AccessRosterWireEnvelope {
  readonly tenant_id?: string;
  readonly continuity_health?: {
    readonly active_finops_admin_count?: number;
    readonly active_catalog_steward_count?: number;
    readonly active_safety_approver_count?: number;
    readonly healthy_two_key_continuity?: boolean;
    readonly warnings?: readonly string[];
  };
  readonly principals?: ReadonlyArray<{
    readonly entra_oid: string;
    readonly display_name: string;
    readonly upn: string;
    readonly is_external_guest?: boolean;
    readonly onboarding_state?: string;
    readonly active_roles?: readonly string[];
  }>;
  readonly bindings?: readonly TenantUserRoleBindingDto[];
  readonly role_bindings?: readonly TenantUserRoleBindingDto[];
  readonly proposals?: readonly TenantUserAccessProposalDto[];
  readonly pending_proposals?: readonly TenantUserAccessProposalDto[];
  readonly active_steward_count?: number;
  readonly active_safety_approver_count?: number;
  readonly active_finops_admin_count?: number;
  readonly healthy_two_key_continuity?: boolean;
  readonly peer_signers?: readonly TwoKeyPeerSignerIdentityDto[];
}

// 30. GET /api/v1/ops/users/access-roster
export async function fetchTenantAccessRoster(
  personaLens: PersonaLensSelection
): Promise<TenantAccessRosterOverviewDto> {
  const res = await apiFetchJsonWithMeta<AccessRosterWireEnvelope>(
    "/api/v1/ops/users/access-roster",
    {
      method: "GET",
      personaLens,
      requireAuth: true,
      uiActionId: "ops:access-roster",
    }
  );
  const bindings = res.data?.bindings ?? res.data?.role_bindings ?? [];
  const proposals = res.data?.pending_proposals ?? res.data?.proposals ?? [];
  const activeBindings = bindings.filter((b) => b.binding_status === "ACTIVE");
  const stewardOids = new Set(
    activeBindings
      .filter((b) => b.role_code === "CATALOG_STEWARD")
      .map((b) => b.entra_oid)
  );
  const safetyOids = new Set(
    activeBindings
      .filter((b) => b.role_code === "SAFETY_APPROVER")
      .map((b) => b.entra_oid)
  );
  const finopsOids = new Set(
    activeBindings
      .filter((b) => b.role_code === "FINOPS_ADMIN")
      .map((b) => b.entra_oid)
  );
  const ch = res.data?.continuity_health;
  const activeStewards =
    ch?.active_catalog_steward_count ?? res.data?.active_steward_count ?? stewardOids.size;
  const activeSafety =
    ch?.active_safety_approver_count ?? res.data?.active_safety_approver_count ?? safetyOids.size;
  const activeFinops =
    ch?.active_finops_admin_count ?? res.data?.active_finops_admin_count ?? finopsOids.size;
  const distinctTwoKeyPossible =
    activeStewards >= 1 &&
    activeSafety >= 1 &&
    new Set([...stewardOids, ...safetyOids]).size >= 2;
  const healthyContinuity =
    ch?.healthy_two_key_continuity ??
    res.data?.healthy_two_key_continuity ??
    (activeStewards >= 2 && activeSafety >= 2 && distinctTwoKeyPossible);

  const groupedByOid = new Map<
    string,
    { display_name: string; upn_snapshot: string; roles: string[] }
  >();
  for (const b of activeBindings) {
    if (
      b.role_code === "CATALOG_STEWARD" ||
      b.role_code === "SAFETY_APPROVER" ||
      b.role_code === "FINOPS_ADMIN"
    ) {
      const existing = groupedByOid.get(b.entra_oid);
      if (existing) {
        if (!existing.roles.includes(b.role_code)) {
          existing.roles.push(b.role_code);
        }
      } else {
        groupedByOid.set(b.entra_oid, {
          display_name: b.display_name,
          upn_snapshot: b.upn,
          roles: [b.role_code],
        });
      }
    }
  }
  const derivedSigners: TwoKeyPeerSignerIdentityDto[] = Array.from(
    groupedByOid.entries()
  ).map(([oid, info]) => ({
    entra_oid: oid,
    display_name: info.display_name,
    upn_snapshot: info.upn_snapshot,
    roles: info.roles,
  }));

  return {
    bindings,
    proposals,
    active_steward_count: activeStewards,
    active_safety_approver_count: activeSafety,
    active_finops_admin_count: activeFinops,
    healthy_two_key_continuity: healthyContinuity,
    peer_signers: res.data?.peer_signers ?? derivedSigners,
  };
}

export interface GrantUserRoleRequestPayload {
  readonly target_entra_oid: string;
  /** Directory tenant of the target, from the directory search. Omit for a person already on the team. */
  readonly target_entra_tid?: string | null;
  readonly target_display_name: string;
  readonly target_upn: string;
  readonly role_code: SystemRoleCode;
  readonly confirm_external_guest: boolean;
  readonly justification: string;
  readonly enroll_in_routing_roster?: boolean;
  readonly is_senior_reviewer?: boolean;
  readonly max_wip_cap?: number;
  readonly specialty_families?: readonly string[];
}

export interface GrantUserRoleResponseDto {
  readonly execution_lane?: "ONE_TOUCH_GRANTED" | "TWO_TOUCH_PROPOSED" | string;
  readonly mode?: "ONE_TOUCH_GRANTED" | "TWO_TOUCH_PROPOSED" | string;
  readonly status?: string;
  readonly binding?: TenantUserRoleBindingDto | null;
  readonly proposal?: TenantUserAccessProposalDto | null;
  readonly worm_event_id?: string | null;
  readonly committed_wal_lsn?: string | null;
}

// 31. POST /api/v1/ops/users/grants
export async function postGrantTenantUserRole(
  personaLens: PersonaLensSelection,
  payload: GrantUserRoleRequestPayload
): Promise<GrantUserRoleResponseDto> {
  const body = {
    target_entra_oid: payload.target_entra_oid,
    target_entra_tid: payload.target_entra_tid ? payload.target_entra_tid : null,
    target_display_name: payload.target_display_name,
    target_upn: payload.target_upn,
    requested_role_code: payload.role_code,
    confirm_external_guest: payload.confirm_external_guest,
    justification: payload.justification,
    enroll_in_routing_roster: payload.enroll_in_routing_roster ?? false,
    is_senior_reviewer: payload.is_senior_reviewer ?? false,
    max_wip_cap: payload.max_wip_cap ?? 8,
    specialty_families: payload.specialty_families ? [...payload.specialty_families] : [],
  };
  const res = await apiFetchJsonWithMeta<GrantUserRoleResponseDto>(
    "/api/v1/ops/users/grants",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      body,
      uiActionId: "ops:grant-user-role",
    }
  );
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty user role grant response.");
  }
  return res.data;
}

// 32. POST /api/v1/ops/users/proposals/{proposal_id}/countersign
export async function postCountersignUserAccessProposal(
  personaLens: PersonaLensSelection,
  proposalId: string,
  countersignNote = "Peer reviewer verified directory identity and countersigned role grant."
): Promise<{
  readonly proposal?: TenantUserAccessProposalDto;
  readonly binding?: TenantUserRoleBindingDto;
  readonly worm_event_id?: string | null;
  readonly committed_wal_lsn?: string | null;
}> {
  const res = await apiFetchJsonWithMeta<{
    readonly proposal?: TenantUserAccessProposalDto;
    readonly binding?: TenantUserRoleBindingDto;
    readonly worm_event_id?: string | null;
    readonly committed_wal_lsn?: string | null;
  }>(`/api/v1/ops/users/proposals/${encodeURIComponent(proposalId)}/countersign`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: { note: countersignNote },
    uiActionId: "ops:countersign-user-proposal",
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty user access proposal countersign response.");
  }
  return res.data;
}

// 33. POST /api/v1/ops/users/{target_oid}/revoke
export async function postRevokeTenantUserAccess(
  personaLens: PersonaLensSelection,
  targetOid: string,
  payload: {
    readonly role_codes?: readonly SystemRoleCode[];
    readonly suspend_all_access: boolean;
    readonly reason: string;
    readonly continuity_override_reason?: string | null;
  }
): Promise<{
  readonly suspended?: boolean;
  readonly routing_roster_disabled?: boolean;
  readonly revoked_roles?: readonly string[];
  readonly worm_event_id?: string | null;
  readonly committed_wal_lsn?: string | null;
}> {
  const res = await apiFetchJsonWithMeta<{
    readonly suspended?: boolean;
    readonly routing_roster_disabled?: boolean;
    readonly revoked_roles?: readonly string[];
    readonly worm_event_id?: string | null;
    readonly committed_wal_lsn?: string | null;
  }>(`/api/v1/ops/users/${encodeURIComponent(targetOid)}/revoke`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    body: {
      role_codes_to_revoke: payload.role_codes ? [...payload.role_codes] : [],
      suspend_all_access: payload.suspend_all_access,
      reason: payload.reason,
      continuity_override_reason: payload.continuity_override_reason ?? null,
    },
    uiActionId: "ops:revoke-user-access",
  });
  if (!res.data) {
    throw new ApiHttpError(res.status, "Empty user access revoke response.");
  }
  return res.data;
}


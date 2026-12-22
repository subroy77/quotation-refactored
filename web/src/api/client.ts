/**
 * Typed Same-Origin API Client (`web/src/api/client.ts` — Q-S1P-15 / Q-S1P-16 / CA-02).
 * Automatically attaches RAM Bearer JWT + `X-Active-Role-Filter` Persona Lens header.
 */

import {
  clearInMemoryAccessToken,
  getInMemoryAccessToken,
  hasActiveWorkbenchAuth,
  setSessionCookieAuthenticated,
} from "../auth/pkceOidcClient";
import {
  clearClientTraceRingBuffer,
  deriveUiActionId,
  mintW3cTraceparent,
  recordClientTraceEntry,
  sanitizeUrlForTrace,
} from "../observability/traceContext";
import { clearActiveQuoteContextStore } from "../state/activeQuoteContextStore";
import {
  beginSlowColdWakeGet,
  isServerConfirmedAwake,
  markServerConfirmedAwake,
  markServerPotentiallyAsleep,
  publishEpochUpdated,
  publishSupplyBatchStarted,
  reportUiDiagnosticError,
  sessionExpiredSignal,
  tripSessionExpiredNotice,
} from "../state/coldWakeStore";
import type {
  AdminMigrationsPayload,
  ArtifactOpticalManifestDto,
  AuthBootstrapConfig,
  BatchExecutionModeCode,
  BatchProgressSnapshotDto,
  BatchTriageQueueSnapshotDto,
  CachedPagePngResult,
  CheckHashesResponseDto,
  CohortBarrierStatusSnapshotDto,
  CohortRatificationOutcomeDto,
  CompiledFamilyExplorerDetailDto,
  CompilerDrainRunReportDto,
  CompilerFamiliesListResponseDto,
  DecodeModelCodeResponseDto,
  DiscoveredExternalCandidateDto,
  DiscoveryAdmitOutcomeDto,
  DiscoveryPollRunReportDto,
  DiscoveryTrayResponseDto,
  EvaluateOemDutyResponseDto,
  ExternalConnectorDto,
  ExternalConnectorKindCode,
  FinOpsSummaryPayload,
  GovernanceWormPinsPayload,
  HealthzPayload,
  JobExclusionOutcomeDto,
  LatestBatchPayloadDto,
  LegacySummaryPayload,
  OutboxSummarySnapshotDto,
  OverlapResolutionModeCode,
  PersonaLensSelection,
  PinHydrotestDivisorResponseDto,
  PrincipalProfilePayload,
  ProposedArtifactSliceDto,
  RatifySafetyPacksResponseDto,
  ReadyTriagePageSnapshotDto,
  ReconciliationConflictTicketDto,
  ResolveSafetyConflictResponseDto,
  ResolveStewardTriageResponseDto,
  RollingBuildWorkspaceSummaryDto,
  SafetyStudioOverviewDto,
  SafetyWhatIfResponseDto,
  SasCommitResponseDto,
  SasInitResponseDto,
  SignTestGovernancePinResponse,
  SinglePageOpticalAnchorsDto,
  CorpusTriageRunResponseDto,
  StartTestBatchResponseDto,
  StationeryPreviewRenderDto,
  StationeryStudioOverviewDto,
  StewardTriageAskReproposeResponseDto,
  SupplyArtifactsInventoryPayload,
  SupplyBatchProgressSnapshotDto,
  SupplyIngestionJobSummaryDto,
  SupplySourceArtifactDto,
  TemplateArtifactSlotCode,
  TemplatePackBindingDto,
  TemplateUploadRejectionDetailDto,
  TemplateUploadSuccessDto,
  TriggerOpticalExtractionResponseDto,
  UpsertStatutoryCertificateResponseDto,
  MarketProfileScopeCode,
  EpochReleaseOverviewDto,
  EpochSealReceiptDto,
  PreferencesStudioOverviewDto,
  PreferencesWhatIfResponseDto,
  QuarantineGraphicHoldsReceiptDto,
  ResolveStewardGrammarConflictReceiptDto,
  SafetyCosignRecordDto,
  UpdateMaterialCostTierResponseDto,
  UpdateSlotOptionPreferenceResponseDto,
  AnchorShiftRebaseReportDto,
  CadAndPadSimulationDto,
  CanaryEvaluationReceiptDto,
  GuildStudioOverviewDto,
  ModelResidencyOverviewDto,
  ModelResidencySelfTestDto,
  CustomEngineeringSandboxEvalDto,
  EmergencyHotfixForkReceiptDto,
  PrecedentInboxOverviewDto,
  PrecedentMiningRunDto,
  ActiveReferencePackResponseDto,
  CatalogFeedbackNoteDto,
  FieldRuleNominationDto,
  ManualQuoteDraftDto,
  PendingOrActiveStewardOverlayDto,
  ReferenceDeskSolveResponseDto,
  RuleBoundaryWitnessCaseDto,
  RuleSentencePillProjectionDto,
  SupplyStudioGovernanceOverviewDto,
  CompilerDiagnosticProposalDto,
  CrossSliceJoinDryRunResultDto,
  FamilyCausalProofDagDto,
  OverlayRebaseReceiptViewDto,
  RecallBlastRadiusReportViewDto,
  SupplyAdvisoryMode,
  SupplyAdvisoryResponseDto,
  SupplyGovernanceProposalDto,
  SupplyPavaCalibrationOverviewDto,
  TriageReanalysisDiffViewDto,
  VerticalPackBindingDto,
} from "../types/api";

export class ApiHttpError extends Error {
  public readonly status: number;
  public readonly detail: string;
  public readonly detailPayload?: unknown;
  public readonly etag?: string | null;

  public constructor(
    status: number,
    detail: string,
    options?: { readonly detailPayload?: unknown; readonly etag?: string | null }
  ) {
    super(detail);
    this.name = "ApiHttpError";
    this.status = status;
    this.detail = detail;
    this.detailPayload = options?.detailPayload;
    this.etag = options?.etag ?? null;
  }
}

export const CSRF_REQUESTED_WITH_VALUE = "QuotationWorkbench";
export const COLD_WAKE_STATE_EVENT = "workbench:cold-wake-state";

export interface ApiFetchOptions {
  readonly method?: "GET" | "POST" | "PUT" | "PATCH";
  readonly personaLens?: PersonaLensSelection;
  readonly requireAuth?: boolean;
  readonly allowSessionProbe?: boolean;
  readonly body?: unknown;
  readonly signal?: AbortSignal;
  readonly timeoutMs?: number;
  readonly ifMatch?: string;
  readonly ifNoneMatch?: string;
  readonly extraHeaders?: Readonly<Record<string, string>>;
  readonly uiActionId?: string;
}

export interface ApiFetchRawOptions {
  readonly method?: "GET" | "POST" | "PUT" | "PATCH";
  readonly personaLens?: PersonaLensSelection;
  readonly requireAuth?: boolean;
  readonly accept?: string;
  readonly contentType?: string;
  readonly body?: BodyInit | null;
  readonly signal?: AbortSignal;
  readonly timeoutMs?: number;
  readonly ifNoneMatch?: string;
  readonly allowNotModified?: boolean;
  readonly extraHeaders?: Readonly<Record<string, string>>;
  readonly uiActionId?: string;
}

export interface ApiFetchMetaResult<T> {
  readonly status: number;
  readonly data: T | null;
  readonly etag: string | null;
}

// Monotonic Supply PG16 WAL LSN fence (`Q-SS-64`): updated from X-Committed-Wal-Lsn / committed_wal_lsn.
let supplyLastCommittedWalLsn: string | null = null;

function parseWalLsnParts(lsn: string | null | undefined): [number, number] | null {
  if (!lsn) {
    return null;
  }
  const m = /^([0-9A-Fa-f]{1,8})\/([0-9A-Fa-f]{1,8})$/.exec(lsn.trim());
  if (!m) {
    return null;
  }
  const hi = Number.parseInt(m[1]!, 16);
  const lo = Number.parseInt(m[2]!, 16);
  if (!Number.isFinite(hi) || !Number.isFinite(lo)) {
    return null;
  }
  return [hi >>> 0, lo >>> 0];
}

export function compareWalLsn(a: string, b: string): number {
  const pa = parseWalLsnParts(a);
  const pb = parseWalLsnParts(b);
  if (!pa || !pb) {
    return a.localeCompare(b);
  }
  if (pa[0] !== pb[0]) {
    return pa[0] < pb[0] ? -1 : 1;
  }
  if (pa[1] !== pb[1]) {
    return pa[1] < pb[1] ? -1 : 1;
  }
  return 0;
}

export function getSupplyLastCommittedWalLsn(): string | null {
  return supplyLastCommittedWalLsn;
}

export function clearWorkbenchClientRamCaches(): void {
  supplyLastCommittedWalLsn = null;
  // Brochure page images and the reference pack belong to the signed-in user's tenant.
  ramPagePngCache.clear();
  ramReferencePackCache = null;
  clearClientTraceRingBuffer();
  clearActiveQuoteContextStore();
}

export function advanceSupplyCommittedWalLsn(candidate: string | null | undefined): void {
  if (!candidate || !parseWalLsnParts(candidate)) {
    return;
  }
  if (!supplyLastCommittedWalLsn || compareWalLsn(supplyLastCommittedWalLsn, candidate) < 0) {
    supplyLastCommittedWalLsn = candidate.toUpperCase();
  }
}

function appendMinWalLsnToSupplyPath(path: string, lsn: string | null): string {
  if (!lsn || !path.startsWith("/api/v1/supply/")) {
    return path;
  }
  if (path.includes("min_wal_lsn=")) {
    return path;
  }
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}min_wal_lsn=${encodeURIComponent(lsn)}`;
}

export function classifyAuthAndRevocationError(
  responseStatus: number,
  token: string | null,
  parsedPayload: unknown,
  detailMessage: string,
  options?: { readonly allowSessionProbe?: boolean }
): {
  readonly isRevocationFailClosed: boolean;
  readonly isStepUpReauthRequired: boolean;
} {
  const errorCode = extractApiErrorCode(parsedPayload);
  const isRevocationFailClosed =
    responseStatus === 503 &&
    (errorCode === "AUTH_REVOCATION_STORE_UNAVAILABLE" ||
      detailMessage.includes("AUTH_REVOCATION_STORE_UNAVAILABLE"));
  const isStepUpReauthRequired =
    responseStatus === 401 &&
    (errorCode === "STEP_UP_REAUTH_REQUIRED" ||
      detailMessage.includes("STEP_UP_REAUTH_REQUIRED"));
  const isGraphDelimitedRequired =
    errorCode === "GRAPH_DELEGATED_TOKEN_REQUIRED" ||
    detailMessage.includes("GRAPH_DELEGATED_TOKEN_REQUIRED");
  if (responseStatus === 401 && !token && !isStepUpReauthRequired) {
    setSessionCookieAuthenticated(false);
  }
  if (
    responseStatus === 401 &&
    !isStepUpReauthRequired &&
    !isGraphDelimitedRequired &&
    !options?.allowSessionProbe
  ) {
    clearInMemoryAccessToken();
    tripSessionExpiredNotice(detailMessage || "Your sign-in session expired.");
  }
  return { isRevocationFailClosed, isStepUpReauthRequired };
}

export function extractApiErrorCode(parsedPayload: unknown): string | null {
  if (typeof parsedPayload !== "object" || parsedPayload === null) {
    return null;
  }
  const obj = parsedPayload as {
    detail?: unknown;
    error_code?: unknown;
    code?: unknown;
    conflict_code?: unknown;
  };
  if (typeof obj.detail === "object" && obj.detail !== null) {
    const nested = obj.detail as {
      error_code?: unknown;
      code?: unknown;
      conflict_code?: unknown;
    };
    if (typeof nested.error_code === "string" && nested.error_code.length > 0) {
      return nested.error_code;
    }
    if (typeof nested.code === "string" && nested.code.length > 0) {
      return nested.code;
    }
    if (typeof nested.conflict_code === "string" && nested.conflict_code.length > 0) {
      return nested.conflict_code;
    }
  }
  if (typeof obj.error_code === "string" && obj.error_code.length > 0) {
    return obj.error_code;
  }
  if (typeof obj.code === "string" && obj.code.length > 0) {
    return obj.code;
  }
  if (typeof obj.conflict_code === "string" && obj.conflict_code.length > 0) {
    return obj.conflict_code;
  }
  if (typeof obj.detail === "string" && obj.detail.length > 0) {
    if (obj.detail.includes("AUTH_REVOCATION_STORE_UNAVAILABLE")) {
      return "AUTH_REVOCATION_STORE_UNAVAILABLE";
    }
    if (obj.detail.includes("STEP_UP_REAUTH_REQUIRED")) {
      return "STEP_UP_REAUTH_REQUIRED";
    }
  }
  return null;
}

export function extractApiErrorMessage(parsedPayload: unknown, fallback: string): string {
  if (typeof parsedPayload !== "object" || parsedPayload === null) {
    return fallback;
  }
  const obj = parsedPayload as {
    detail?: unknown;
    error?: unknown;
    message?: unknown;
    conflict_code?: unknown;
    error_code?: unknown;
    code?: unknown;
  };
  if (typeof obj.detail === "string" && obj.detail.length > 0) {
    return obj.detail;
  }
  if (typeof obj.detail === "object" && obj.detail !== null) {
    const nested = obj.detail as {
      detail?: unknown;
      message?: unknown;
      conflict_code?: unknown;
      error_code?: unknown;
      code?: unknown;
    };
    if (typeof nested.detail === "string" && nested.detail.length > 0) {
      return nested.detail;
    }
    if (typeof nested.message === "string" && nested.message.length > 0) {
      return nested.message;
    }
    if (typeof nested.conflict_code === "string" && nested.conflict_code.length > 0) {
      return nested.conflict_code;
    }
    if (typeof nested.error_code === "string" && nested.error_code.length > 0) {
      return nested.error_code;
    }
    if (typeof nested.code === "string" && nested.code.length > 0) {
      return nested.code;
    }
    return JSON.stringify(obj.detail);
  }
  if (typeof obj.error === "string" && obj.error.length > 0) {
    return obj.error;
  }
  if (typeof obj.message === "string" && obj.message.length > 0) {
    return obj.message;
  }
  if (typeof obj.conflict_code === "string" && obj.conflict_code.length > 0) {
    return obj.conflict_code;
  }
  if (typeof obj.error_code === "string" && obj.error_code.length > 0) {
    return obj.error_code;
  }
  if (typeof obj.code === "string" && obj.code.length > 0) {
    return obj.code;
  }
  return fallback;
}

export async function apiFetchJsonWithMeta<T>(
  path: string,
  options?: ApiFetchOptions
): Promise<ApiFetchMetaResult<T>> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
    ...(options?.extraHeaders ?? {}),
  };

  const token = getInMemoryAccessToken();
  if (
    sessionExpiredSignal.value?.expired &&
    options?.requireAuth &&
    !options?.allowSessionProbe
  ) {
    throw new ApiHttpError(
      401,
      sessionExpiredSignal.value.reason || "Your sign-in session expired. Sign in again to continue."
    );
  }
  if (token && !headers["Authorization"]) {
    headers["Authorization"] = `Bearer ${token}`;
  } else if (
    !token &&
    options?.requireAuth &&
    !hasActiveWorkbenchAuth() &&
    !options?.allowSessionProbe
  ) {
    throw new ApiHttpError(
      401,
      "Not signed in. Click 'Sign in with Microsoft (Outlook)' to continue."
    );
  }

  if (options?.personaLens && options.personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = options.personaLens;
  }
  if (options?.ifMatch) {
    headers["If-Match"] = options.ifMatch;
  }
  if (options?.ifNoneMatch) {
    headers["If-None-Match"] = options.ifNoneMatch;
  }

  let bodyStr: string | undefined;
  if (options?.body !== undefined) {
    headers["Content-Type"] = "application/json";
    bodyStr = JSON.stringify(options.body);
  }

  const method = options?.method ?? "GET";
  const mintedTrace = mintW3cTraceparent();
  const uiActionId = deriveUiActionId(method, path, options?.uiActionId);
  if (!headers["traceparent"]) {
    headers["traceparent"] = mintedTrace.traceparent;
  }
  if (!headers["X-UI-Action-Id"]) {
    headers["X-UI-Action-Id"] = uiActionId;
  }
  const tStart = typeof performance !== "undefined" ? performance.now() : Date.now();
  const activeMinWalLsn =
    method === "GET" && path.startsWith("/api/v1/supply/") ? supplyLastCommittedWalLsn : null;
  if (activeMinWalLsn) {
    headers["X-Min-Wal-Lsn"] = activeMinWalLsn;
  }
  const requestPath =
    method === "GET" ? appendMinWalLsnToSupplyPath(path, activeMinWalLsn) : path;
  // Cold-wake resilience (`minReplicas: 0` Azure ACA wake): give idempotent GETs 75s + 1 automatic retry
  // and update the typed `@preact/signals` coldWakeStore after 5s instead of flashing an error banner mid-startup.
  const effectiveTimeoutMs = options?.timeoutMs ?? (method === "GET" ? 75_000 : 300_000);
  const maxAttempts = method === "GET" ? 2 : 1;

  const slowWakeHandle: { release: (() => void) | null } = { release: null };
  const serverConfirmedAwake = isServerConfirmedAwake();
  const slowNoticeTimer =
    method === "GET" && !serverConfirmedAwake
      ? globalThis.setTimeout(() => {
          if (isServerConfirmedAwake()) {
            return;
          }
          slowWakeHandle.release = beginSlowColdWakeGet();
        }, 5_000)
      : null;

  try {
    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
      const timeoutCtrl = new AbortController();
      const onCallerAbort = (): void => {
        timeoutCtrl.abort(options?.signal?.reason);
      };
      if (options?.signal) {
        if (options.signal.aborted) {
          timeoutCtrl.abort(options.signal.reason);
        } else {
          options.signal.addEventListener("abort", onCallerAbort, { once: true });
        }
      }
      const timerId = globalThis.setTimeout(() => {
        timeoutCtrl.abort();
      }, effectiveTimeoutMs);

      let response: Response;
      try {
        response = await fetch(requestPath, {
          method,
          credentials: "same-origin",
          headers,
          body: bodyStr,
          signal: timeoutCtrl.signal,
        });
      } catch (err) {
        if (options?.signal?.aborted) {
          throw err;
        }
        markServerPotentiallyAsleep();
        if (timeoutCtrl.signal.aborted) {
          if (attempt < maxAttempts) {
            await new Promise<void>((resolve) => {
              globalThis.setTimeout(resolve, 600);
            });
            continue;
          }
          throw new ApiHttpError(
            504,
            `Workbench server took longer than ${Math.round(effectiveTimeoutMs / 1000)}s to wake from sleep — please click Refresh.`
          );
        }
        if (attempt < maxAttempts) {
          await new Promise<void>((resolve) => {
            globalThis.setTimeout(resolve, 600);
          });
          continue;
        }
        throw err;
      } finally {
        globalThis.clearTimeout(timerId);
        options?.signal?.removeEventListener("abort", onCallerAbort);
      }

      if (response.status < 500) {
        markServerConfirmedAwake();
      }

      const etag = response.headers.get("ETag");
      const respTraceId = (response.headers.get("X-Trace-Id") ?? mintedTrace.w3cTraceId).trim();
      const elapsedMs = Math.max(
        1,
        Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - tStart)
      );
      if (response.status === 304) {
        recordClientTraceEntry({
          w3cTraceId: respTraceId,
          spanId: mintedTrace.spanId,
          traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
          uiActionId,
          method,
          sanitizedPath: sanitizeUrlForTrace(requestPath),
          httpStatus: 304,
          walLsn: response.headers.get("X-Committed-Wal-Lsn"),
          durationMs: elapsedMs,
          recordedAtIso: new Date().toISOString(),
          isError: false,
        });
        return { status: 304, data: null, etag };
      }

      if (!response.ok) {
        let parsedPayload: unknown = undefined;
        let detailMessage = response.statusText || `HTTP ${response.status}`;
        try {
          const jsonErr: unknown = await response.json();
          parsedPayload = jsonErr;
          detailMessage = extractApiErrorMessage(jsonErr, detailMessage);
        } catch {
          // Keep status fallback when upstream proxy emits plain text
        }
        recordClientTraceEntry({
          w3cTraceId: respTraceId,
          spanId: mintedTrace.spanId,
          traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
          uiActionId,
          method,
          sanitizedPath: sanitizeUrlForTrace(requestPath),
          httpStatus: response.status,
          walLsn: response.headers.get("X-Committed-Wal-Lsn"),
          durationMs: elapsedMs,
          recordedAtIso: new Date().toISOString(),
          isError: true,
        });
        const errorCode = extractApiErrorCode(parsedPayload);
        const isRevocationFailClosed =
          response.status === 503 &&
          (errorCode === "AUTH_REVOCATION_STORE_UNAVAILABLE" ||
            detailMessage.includes("AUTH_REVOCATION_STORE_UNAVAILABLE"));
        const isStepUpReauthRequired =
          response.status === 401 &&
          (errorCode === "STEP_UP_REAUTH_REQUIRED" ||
            detailMessage.includes("STEP_UP_REAUTH_REQUIRED"));
        if (
          !isRevocationFailClosed &&
          (response.status === 502 || response.status === 503 || response.status === 504)
        ) {
          markServerPotentiallyAsleep();
          if (attempt < maxAttempts) {
            await new Promise<void>((resolve) => {
              globalThis.setTimeout(resolve, 1_200);
            });
            continue;
          }
        }
        if (response.status === 401 && !token && !isStepUpReauthRequired) {
          setSessionCookieAuthenticated(false);
        }
        const isGraphDelimitedRequired =
          errorCode === "GRAPH_DELEGATED_TOKEN_REQUIRED" ||
          detailMessage.includes("GRAPH_DELEGATED_TOKEN_REQUIRED");
        if (
          response.status === 401 &&
          !isStepUpReauthRequired &&
          !isGraphDelimitedRequired &&
          !options?.allowSessionProbe
        ) {
          clearInMemoryAccessToken();
          tripSessionExpiredNotice(detailMessage || "Your sign-in session expired.");
        }
        throw new ApiHttpError(response.status, detailMessage, {
          detailPayload: parsedPayload,
          etag,
        });
      }

      // A successful response may have no body (204, or 200/202 with nothing in it).
      const rawBodyText = response.status === 204 ? "" : await response.text();
      const data = (rawBodyText.trim() === "" ? null : JSON.parse(rawBodyText)) as T;
      const headerWalLsn = response.headers.get("X-Committed-Wal-Lsn");
      const bodyWalLsn =
        typeof data === "object" && data !== null && "committed_wal_lsn" in data
          ? (data as { committed_wal_lsn?: unknown }).committed_wal_lsn
          : null;
      const resolvedWalLsn =
        headerWalLsn ?? (typeof bodyWalLsn === "string" ? bodyWalLsn : null);
      advanceSupplyCommittedWalLsn(resolvedWalLsn);
      recordClientTraceEntry({
        w3cTraceId: respTraceId,
        spanId: mintedTrace.spanId,
        traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
        uiActionId,
        method,
        sanitizedPath: sanitizeUrlForTrace(requestPath),
        httpStatus: response.status,
        walLsn: resolvedWalLsn,
        durationMs: elapsedMs,
        recordedAtIso: new Date().toISOString(),
        isError: false,
      });
      return { status: response.status, data, etag };
    }
    throw new ApiHttpError(504, `Request to ${path} failed after cold-wake retry.`);
  } finally {
    if (slowNoticeTimer !== null) {
      globalThis.clearTimeout(slowNoticeTimer);
    }
    if (slowWakeHandle.release !== null) {
      slowWakeHandle.release();
    }
  }
}

export async function apiFetchRaw(
  path: string,
  options?: ApiFetchRawOptions
): Promise<Response> {
  const method = options?.method ?? "GET";
  const mintedTrace = mintW3cTraceparent();
  const uiActionId = deriveUiActionId(method, path, options?.uiActionId);
  const headers: Record<string, string> = {
    Accept: options?.accept ?? "*/*",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
    traceparent: mintedTrace.traceparent,
    "X-UI-Action-Id": uiActionId,
    ...(options?.extraHeaders ?? {}),
  };
  if (options?.contentType) {
    headers["Content-Type"] = options.contentType;
  }
  const token = getInMemoryAccessToken();
  if (sessionExpiredSignal.value?.expired && options?.requireAuth) {
    throw new ApiHttpError(
      401,
      sessionExpiredSignal.value.reason || "Your sign-in session expired. Sign in again to continue."
    );
  }
  if (token && !headers["Authorization"]) {
    headers["Authorization"] = `Bearer ${token}`;
  } else if (!token && options?.requireAuth && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  if (options?.personaLens && options.personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = options.personaLens;
  }
  if (options?.ifNoneMatch) {
    headers["If-None-Match"] = options.ifNoneMatch;
  }

  const ctrl = new AbortController();
  const onCallerAbort = (): void => ctrl.abort(options?.signal?.reason);
  if (options?.signal) {
    if (options.signal.aborted) {
      ctrl.abort(options.signal.reason);
    } else {
      options.signal.addEventListener("abort", onCallerAbort, { once: true });
    }
  }
  const timerId =
    options?.timeoutMs && options.timeoutMs > 0
      ? globalThis.setTimeout(() => ctrl.abort(), options.timeoutMs)
      : null;
  const tStart = typeof performance !== "undefined" ? performance.now() : Date.now();
  try {
    const resp = await fetch(path, {
      method,
      credentials: "same-origin",
      headers,
      body: options?.body ?? undefined,
      signal: ctrl.signal,
    });
    const respTraceId = (resp.headers.get("X-Trace-Id") ?? mintedTrace.w3cTraceId).trim();
    const elapsedMs = Math.max(
      1,
      Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - tStart)
    );
    if (resp.status === 304 && options?.allowNotModified) {
      recordClientTraceEntry({
        w3cTraceId: respTraceId,
        spanId: mintedTrace.spanId,
        traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
        uiActionId,
        method,
        sanitizedPath: sanitizeUrlForTrace(path),
        httpStatus: 304,
        walLsn: resp.headers.get("X-Committed-Wal-Lsn"),
        durationMs: elapsedMs,
        recordedAtIso: new Date().toISOString(),
        isError: false,
      });
      return resp;
    }
    if (!resp.ok) {
      let parsedPayload: unknown = undefined;
      let detailMessage = resp.statusText || `HTTP ${resp.status}`;
      try {
        parsedPayload = (await resp.json()) as unknown;
        detailMessage = extractApiErrorMessage(parsedPayload, detailMessage);
      } catch {
        // Keep status fallback when upstream proxy returns plain text
      }
      classifyAuthAndRevocationError(resp.status, token, parsedPayload, detailMessage);
      recordClientTraceEntry({
        w3cTraceId: respTraceId,
        spanId: mintedTrace.spanId,
        traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
        uiActionId,
        method,
        sanitizedPath: sanitizeUrlForTrace(path),
        httpStatus: resp.status,
        walLsn: resp.headers.get("X-Committed-Wal-Lsn"),
        durationMs: elapsedMs,
        recordedAtIso: new Date().toISOString(),
        isError: true,
      });
      throw new ApiHttpError(resp.status, detailMessage, {
        detailPayload: parsedPayload,
        etag: resp.headers.get("ETag"),
      });
    }
    recordClientTraceEntry({
      w3cTraceId: respTraceId,
      spanId: mintedTrace.spanId,
      traceparent: headers["traceparent"] ?? mintedTrace.traceparent,
      uiActionId,
      method,
      sanitizedPath: sanitizeUrlForTrace(path),
      httpStatus: resp.status,
      walLsn: resp.headers.get("X-Committed-Wal-Lsn"),
      durationMs: elapsedMs,
      recordedAtIso: new Date().toISOString(),
      isError: false,
    });
    return resp;
  } finally {
    if (timerId !== null) {
      globalThis.clearTimeout(timerId);
    }
    options?.signal?.removeEventListener("abort", onCallerAbort);
  }
}

export async function apiFetchJson<T>(
  path: string,
  options?: {
    method?: "GET" | "POST" | "PUT" | "PATCH";
    personaLens?: PersonaLensSelection;
    requireAuth?: boolean;
    allowSessionProbe?: boolean;
    bodyJson?: unknown;
    timeoutMs?: number;
    signal?: AbortSignal;
    ifMatch?: string;
    extraHeaders?: Readonly<Record<string, string>>;
    uiActionId?: string;
  }
): Promise<T> {
  const result = await apiFetchJsonWithMeta<T>(path, {
    method: options?.method,
    personaLens: options?.personaLens,
    requireAuth: options?.requireAuth,
    allowSessionProbe: options?.allowSessionProbe,
    body: options?.bodyJson,
    timeoutMs: options?.timeoutMs,
    signal: options?.signal,
    ifMatch: options?.ifMatch,
    extraHeaders: options?.extraHeaders,
    uiActionId: options?.uiActionId,
  });
  // No `ifNoneMatch` here: a 304 has no body, and this helper promises a `T`. Callers that
  // send conditional requests use `apiFetchJsonWithMeta` and handle `status === 304`.
  return result.data as T;
}

export function fetchHealthz(): Promise<HealthzPayload> {
  return apiFetchJson<HealthzPayload>("/api/v1/healthz");
}

export function fetchAuthBootstrapConfig(): Promise<AuthBootstrapConfig> {
  return apiFetchJson<AuthBootstrapConfig>("/api/v1/auth/config");
}

export function fetchPrincipalMe(
  personaLens: PersonaLensSelection,
  options?: { allowSessionProbe?: boolean }
): Promise<PrincipalProfilePayload> {
  return apiFetchJson<PrincipalProfilePayload>("/api/v1/auth/me", {
    personaLens,
    requireAuth: true,
    allowSessionProbe: options?.allowSessionProbe,
  });
}

export function postEstablishAuthSession(): Promise<{
  session_established: boolean;
  cookie_name: string;
  ttl_seconds: number;
}> {
  return apiFetchJson<{
    session_established: boolean;
    cookie_name: string;
    ttl_seconds: number;
  }>("/api/v1/auth/session", {
    method: "POST",
    requireAuth: true,
  });
}

export function postLogoutAuthSession(): Promise<{ logged_out: boolean }> {
  return apiFetchJson<{ logged_out: boolean }>("/api/v1/auth/logout", {
    method: "POST",
    allowSessionProbe: true,
  });
}

export function fetchAdminMigrations(personaLens: PersonaLensSelection): Promise<AdminMigrationsPayload> {
  return apiFetchJson<AdminMigrationsPayload>("/api/v1/admin/migrations", {
    personaLens,
    requireAuth: true,
  });
}

export function fetchFinOpsSummary(personaLens: PersonaLensSelection): Promise<FinOpsSummaryPayload> {
  return apiFetchJson<FinOpsSummaryPayload>("/api/v1/finops/summary", {
    personaLens,
    requireAuth: true,
  });
}

export function fetchGovernanceWormPins(
  personaLens: PersonaLensSelection,
  options?: {
    limit?: number;
    offset?: number;
    eventType?: string;
    q?: string;
  }
): Promise<GovernanceWormPinsPayload> {
  const qs = new URLSearchParams();
  if (options?.limit !== undefined) {
    qs.set("limit", String(Math.max(1, Math.min(200, Math.floor(options.limit)))));
  }
  if (options?.offset !== undefined && options.offset > 0) {
    qs.set("offset", String(Math.floor(options.offset)));
  }
  if (options?.eventType && options.eventType !== "ALL") {
    qs.set("event_type", options.eventType);
  }
  if (options?.q && options.q.trim()) {
    qs.set("q", options.q.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<GovernanceWormPinsPayload>(`/api/v1/governance/worm-pins${suffix}`, {
    personaLens,
    requireAuth: true,
  });
}

export function postSignTestGovernancePin(
  personaLens: PersonaLensSelection,
  reasonCode: string = "SCREEN4_LIVE_GOVERNANCE_VERIFICATION_PIN"
): Promise<SignTestGovernancePinResponse> {
  return apiFetchJson<SignTestGovernancePinResponse>("/api/v1/governance/worm-pins/test-pin", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      reason_code: reasonCode,
    },
  });
}

export async function fetchLegacyCartridgeSummary(): Promise<LegacySummaryPayload> {
  const health = await apiFetchJson<HealthzPayload>("/api/v1/healthz");
  const statusNorm = String(health?.status || "").toLowerCase();
  const isHealthy = statusNorm === "ok" || statusNorm === "healthy" || statusNorm === "degraded";
  return {
    cartridge_epoch_id: health?.git_sha || health?.app_env || "LIVE",
    linker_all_passed: isHealthy,
  };
}

export function postStartTestHeartbeatBatch(
  personaLens: PersonaLensSelection,
  options?: {
    executionMode?: BatchExecutionModeCode;
    includePoisonItem?: boolean;
    stepDelayMs?: number;
  }
): Promise<StartTestBatchResponseDto> {
  return apiFetchJson<StartTestBatchResponseDto>("/api/v1/platform/batches/test-heartbeat", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      execution_mode: options?.executionMode ?? "INSTANT_DRAIN",
      include_poison_item: options?.includePoisonItem ?? false,
      step_delay_ms: options?.stepDelayMs ?? 320,
    },
  });
}

export function fetchLatestPlatformBatch(personaLens: PersonaLensSelection): Promise<LatestBatchPayloadDto> {
  return apiFetchJson<LatestBatchPayloadDto>("/api/v1/platform/batches/latest", {
    personaLens,
    requireAuth: true,
  });
}

const BATCH_PROGRESS_FETCH_TIMEOUT_MS = 20_000;

export type BatchProgressPollResult =
  | { kind: "NOT_MODIFIED_304"; etag: string }
  | { kind: "DELTA_200"; etag: string; snapshot: BatchProgressSnapshotDto };

export async function fetchPlatformBatchProgressWithEtag(
  batchId: string,
  options: {
    sinceSeq: number;
    ifNoneMatch: string | null;
    personaLens: PersonaLensSelection;
    signal?: AbortSignal;
  }
): Promise<BatchProgressPollResult> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }

  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = options.personaLens;
  }
  if (options.ifNoneMatch && options.sinceSeq > 0) {
    headers["If-None-Match"] = options.ifNoneMatch;
  }

  const url = `/api/v1/platform/batches/${encodeURIComponent(batchId)}/progress?since_seq=${Math.max(0, Math.floor(options.sinceSeq))}`;
  // A request that never answers must not stall the poller: its next tick is only armed once
  // this one settles.
  const timeoutCtrl = new AbortController();
  const onCallerAbort = (): void => timeoutCtrl.abort();
  if (options.signal?.aborted) {
    timeoutCtrl.abort();
  } else {
    options.signal?.addEventListener("abort", onCallerAbort, { once: true });
  }
  const timeoutId = globalThis.setTimeout(() => timeoutCtrl.abort(), BATCH_PROGRESS_FETCH_TIMEOUT_MS);
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: "GET",
      credentials: "same-origin",
      headers,
      signal: timeoutCtrl.signal,
    });
  } finally {
    globalThis.clearTimeout(timeoutId);
    options.signal?.removeEventListener("abort", onCallerAbort);
  }

  if (resp.status === 304) {
    const etagHeader = resp.headers.get("ETag") ?? options.ifNoneMatch ?? "";
    return { kind: "NOT_MODIFIED_304", etag: etagHeader };
  }

  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string; error?: string };
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback status label
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }

  const snap = (await resp.json()) as BatchProgressSnapshotDto;
  const etagHeader = resp.headers.get("ETag") ?? snap.weak_etag;
  return { kind: "DELTA_200", etag: etagHeader, snapshot: snap };
}

export function postSupplyCheckHashes(
  personaLens: PersonaLensSelection,
  payload: {
    batchLabel: string;
    candidates: Array<{
      client_sha256: string;
      byte_size: number;
      relative_path: string;
    }>;
    /** Batch id from an earlier request of the same drop; these files join that batch. */
    appendToBatchId?: string | null;
  }
): Promise<CheckHashesResponseDto> {
  return apiFetchJson<CheckHashesResponseDto>("/api/v1/supply/uploads/check-hashes", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      door_kind: "D1_WEB_WORKBENCH_DROP",
      batch_label: payload.batchLabel,
      candidates: payload.candidates,
      ...(payload.appendToBatchId ? { append_to_batch_id: payload.appendToBatchId } : {}),
    },
  });
}

export async function postSupplyStreamH1AUpload(
  personaLens: PersonaLensSelection,
  params: {
    batchId: string;
    jobId: string | null;
    clientSha256: string;
    relativePath: string;
    file: File;
    signal?: AbortSignal;
  }
): Promise<{ artifact: SupplySourceArtifactDto; job: SupplyIngestionJobSummaryDto }> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
    "Content-Type": "application/octet-stream",
    "X-Batch-Id": params.batchId,
    "X-Client-Sha256": params.clientSha256,
    "X-Relative-Path": encodeURIComponent(params.relativePath),
    "X-Door-Kind": "D1_WEB_WORKBENCH_DROP",
    "X-Declared-Byte-Size": String(params.file.size),
    "X-Declared-Mime-Type": params.file.type || "application/pdf",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (params.jobId) {
    headers["X-Job-Id"] = params.jobId;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }

  const resp = await fetch("/api/v1/supply/uploads/multipart-stream", {
    method: "POST",
    credentials: "same-origin",
    headers,
    body: params.file,
    signal: params.signal,
  });

  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string; error?: string };
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback status label
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  return (await resp.json()) as { artifact: SupplySourceArtifactDto; job: SupplyIngestionJobSummaryDto };
}

export function postSupplySasInit(
  personaLens: PersonaLensSelection,
  params: {
    batchId: string;
    jobId: string | null;
    relativePath: string;
    declaredMimeType: string;
    declaredByteSize: number;
    clientSha256: string;
  }
): Promise<SasInitResponseDto> {
  return apiFetchJson<SasInitResponseDto>("/api/v1/supply/uploads/sas-init", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      batch_id: params.batchId,
      job_id: params.jobId,
      door_kind: "D1_WEB_WORKBENCH_DROP",
      relative_path: params.relativePath,
      declared_mime_type: params.declaredMimeType,
      declared_byte_size: params.declaredByteSize,
      client_sha256: params.clientSha256,
    },
  });
}

export async function putBlobSasBlocksDirect(
  sasUploadUrl: string,
  file: File,
  blockChunkBytes: number,
  options: {
    acquireChunkSlot: () => Promise<() => void>;
    signal?: AbortSignal;
  }
): Promise<void> {
  const blockIds: string[] = [];
  const blockTasks: Array<Promise<void>> = [];
  let idx = 0;

  for (let offset = 0; offset < file.size; offset += blockChunkBytes) {
    idx += 1;
    const rawId = `blk-${String(idx).padStart(6, "0")}`;
    const b64Id = btoa(rawId);
    blockIds.push(b64Id);
    const sliceBlob = file.slice(offset, Math.min(file.size, offset + blockChunkBytes));

    blockTasks.push(
      (async () => {
        const release = await options.acquireChunkSlot();
        try {
          const sep = sasUploadUrl.includes("?") ? "&" : "?";
          const url = `${sasUploadUrl}${sep}comp=block&blockid=${encodeURIComponent(b64Id)}`;
          const resp = await fetch(url, {
            method: "PUT",
            headers: { "x-ms-version": "2024-11-04" },
            body: sliceBlob,
            signal: options.signal,
          });
          if (!resp.ok) {
            throw new ApiHttpError(resp.status, `Blob PutBlock failed (HTTP ${resp.status})`);
          }
        } finally {
          release();
        }
      })()
    );
  }

  await Promise.all(blockTasks);

  const xmlItems = blockIds.map((id) => `<Latest>${id}</Latest>`).join("");
  const xmlBody = `<?xml version="1.0" encoding="utf-8"?><BlockList>${xmlItems}</BlockList>`;
  const sep = sasUploadUrl.includes("?") ? "&" : "?";
  const commitUrl = `${sasUploadUrl}${sep}comp=blocklist`;
  const commitResp = await fetch(commitUrl, {
    method: "PUT",
    headers: {
      "Content-Type": "application/xml",
      "x-ms-blob-content-type": file.type || "application/pdf",
      "x-ms-version": "2024-11-04",
    },
    body: xmlBody,
    signal: options.signal,
  });
  if (!commitResp.ok) {
    throw new ApiHttpError(commitResp.status, `Blob PutBlockList failed (HTTP ${commitResp.status})`);
  }
}

export function postSupplySasCommit(
  personaLens: PersonaLensSelection,
  uploadId: string
): Promise<SasCommitResponseDto> {
  return apiFetchJson<SasCommitResponseDto>("/api/v1/supply/uploads/sas-commit", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      upload_id: uploadId,
      wait_for_quarantine_scan: true,
    },
  });
}

export function postCancelSupplyBatchPending(
  personaLens: PersonaLensSelection,
  batchId: string
): Promise<{ batch_id: string; cancelled_jobs_count: number }> {
  return apiFetchJson<{ batch_id: string; cancelled_jobs_count: number }>(
    `/api/v1/supply/batches/${encodeURIComponent(batchId)}/cancel-pending`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {},
    }
  );
}

export function fetchSupplyArtifactsInventory(
  personaLens: PersonaLensSelection,
  options?: {
    limit?: number;
    offset?: number;
    q?: string;
    statusFilter?: "ALL" | "STUDIO_READY" | "PENDING_OCR" | "CERTS_STANDARDS";
    sort?: "recent" | "name_asc" | "name_desc" | "size_desc" | "pages_desc";
    folder?: string;
    includeFolders?: boolean;
  }
): Promise<SupplyArtifactsInventoryPayload> {
  const qs = new URLSearchParams();
  qs.set("limit", String(options?.limit ?? 50));
  qs.set("offset", String(Math.max(0, Math.floor(options?.offset ?? 0))));
  if (options?.q && options.q.trim()) {
    qs.set("q", options.q.trim());
  }
  if (options?.statusFilter && options.statusFilter !== "ALL") {
    qs.set("status_filter", options.statusFilter);
  }
  if (options?.sort && options.sort !== "recent") {
    qs.set("sort", options.sort);
  }
  if (options?.folder && options.folder.trim()) {
    qs.set("folder", options.folder.trim());
  }
  if (options?.includeFolders) {
    qs.set("include_folders", "true");
  }
  return apiFetchJson<SupplyArtifactsInventoryPayload>(`/api/v1/supply/artifacts?${qs.toString()}`, {
    personaLens,
    requireAuth: true,
  });
}

// Bounded RAM-only ETag cache for 300-DPI PNG blobs (zero browser storage, FG-15 compliant)
const RAM_PAGE_PNG_CACHE_MAX = 24;
const ramPagePngCache = new Map<
  string,
  { blob: Blob; etag: string; verifiedBytes: number; serverLatencyMs: number }
>();

export const CURRENT_NORMALIZER_ALGO_REV = 10;

export function fetchArtifactOpticalManifest(
  personaLens: PersonaLensSelection,
  artifactId: string,
  options?: {
    focusPage?: number;
    subSpanRef?: string;
    progressive?: boolean;
    includeAllPageAnchors?: boolean;
  }
): Promise<ArtifactOpticalManifestDto> {
  const qs = new URLSearchParams();
  if (options?.focusPage && options.focusPage >= 1) {
    qs.set("focus_page", String(Math.floor(options.focusPage)));
  }
  if (options?.subSpanRef) {
    qs.set("sub_span_ref", options.subSpanRef);
  }
  if (options?.progressive) {
    qs.set("progressive", "true");
  }
  if (options?.includeAllPageAnchors === false) {
    qs.set("include_all_page_anchors", "false");
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<ArtifactOpticalManifestDto>(
    `/api/v1/supply/artifacts/${encodeURIComponent(artifactId)}/pages${suffix}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function fetchArtifactSinglePageAnchors(
  personaLens: PersonaLensSelection,
  artifactId: string,
  pageNumber: number,
  options?: { hydrateSidecar?: boolean; subSpanRef?: string }
): Promise<SinglePageOpticalAnchorsDto> {
  const qs = new URLSearchParams();
  if (options?.hydrateSidecar === false) {
    qs.set("hydrate_sidecar", "false");
  }
  if (options?.subSpanRef) {
    qs.set("sub_span_ref", options.subSpanRef);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<SinglePageOpticalAnchorsDto>(
    `/api/v1/supply/artifacts/${encodeURIComponent(artifactId)}/pages/${Math.max(1, Math.floor(pageNumber))}/anchors${suffix}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function prefetchCachedPagePngQuietly(
  personaLens: PersonaLensSelection,
  unitSha256: string
): void {
  const normSha = unitSha256.trim().toLowerCase();
  if (!normSha || ramPagePngCache.has(normSha) || !hasActiveWorkbenchAuth()) {
    return;
  }
  void fetchCachedPagePngWithEtag(personaLens, normSha).catch((err: unknown) => {
    reportUiDiagnosticError("prefetchCachedPagePng", err, { quietConsoleOnly: true });
  });
}

export const PNG_FETCH_TIMEOUT_MS = 20_000;
const PNG_FETCH_MAX_ATTEMPTS = 2;

export async function fetchCachedPagePngWithEtag(
  personaLens: PersonaLensSelection,
  unitSha256: string,
  options?: { signal?: AbortSignal; revalidateEtag?: boolean }
): Promise<CachedPagePngResult> {
  const normSha = unitSha256.trim().toLowerCase();
  const cached = ramPagePngCache.get(normSha);
  if (cached && !options?.revalidateEtag) {
    return {
      blob: cached.blob,
      etag: cached.etag,
      httpStatus: 304,
      verifiedBytes: cached.verifiedBytes,
      serverLatencyMs: 0,
      clientRoundtripMs: 0,
    };
  }

  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }

  const headers: Record<string, string> = {
    Accept: "image/png",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }
  if (cached?.etag) {
    headers["If-None-Match"] = cached.etag;
  }

  const callerSignal = options?.signal;
  let lastErr: unknown = null;

  for (let attempt = 1; attempt <= PNG_FETCH_MAX_ATTEMPTS; attempt += 1) {
    if (callerSignal?.aborted) {
      throw new DOMException("Page stream aborted by navigation.", "AbortError");
    }

    const attemptCtrl = new AbortController();
    let timedOut = false;
    const onCallerAbort = (): void => {
      attemptCtrl.abort();
    };
    callerSignal?.addEventListener("abort", onCallerAbort, { once: true });
    const timerId = globalThis.setTimeout(() => {
      timedOut = true;
      attemptCtrl.abort();
    }, PNG_FETCH_TIMEOUT_MS);

    const t0 = performance.now();
    try {
      const resp = await fetch(`/api/v1/supply/cache/pages/${encodeURIComponent(normSha)}/image.png`, {
        method: "GET",
        credentials: "same-origin",
        headers,
        signal: attemptCtrl.signal,
      });
      const clientRoundtripMs = Math.max(1, Math.round(performance.now() - t0));

      if (resp.status === 304 && cached) {
        return {
          blob: cached.blob,
          etag: resp.headers.get("ETag") ?? cached.etag,
          httpStatus: 304,
          verifiedBytes: cached.verifiedBytes,
          serverLatencyMs: 0,
          clientRoundtripMs,
        };
      }

      if (!resp.ok) {
        let parsedErr: unknown = undefined;
        let detail = `HTTP ${resp.status}`;
        try {
          const errBody = (await resp.json()) as { detail?: string; error?: string };
          parsedErr = errBody;
          detail = extractApiErrorMessage(errBody, detail);
        } catch {
          // Keep HTTP status fallback
        }
        const classification = classifyAuthAndRevocationError(
          resp.status,
          token,
          parsedErr,
          detail
        );
        const httpErr = new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
        if (
          !classification.isRevocationFailClosed &&
          (resp.status === 502 || resp.status === 503 || resp.status === 504) &&
          attempt < PNG_FETCH_MAX_ATTEMPTS
        ) {
          lastErr = httpErr;
          await new Promise<void>((resolve) => {
            globalThis.setTimeout(resolve, 350);
          });
          continue;
        }
        throw httpErr;
      }

      const blob = await resp.blob();
      if (blob.size <= 0) {
        throw new ApiHttpError(502, "Caller retrieval verification failed: 0-byte page PNG received.");
      }
      const etag = resp.headers.get("ETag") ?? `"${normSha}"`;
      const verifiedBytes = Number(resp.headers.get("X-Retrieval-Verified-Bytes") ?? blob.size);
      const serverLatencyMs = Number(resp.headers.get("X-Retrieval-Latency-Ms") ?? 1);

      if (ramPagePngCache.size >= RAM_PAGE_PNG_CACHE_MAX) {
        const oldestKey = ramPagePngCache.keys().next().value;
        if (oldestKey) {
          ramPagePngCache.delete(oldestKey);
        }
      }
      ramPagePngCache.set(normSha, { blob, etag, verifiedBytes, serverLatencyMs });

      return {
        blob,
        etag,
        httpStatus: 200,
        verifiedBytes,
        serverLatencyMs,
        clientRoundtripMs,
      };
    } catch (err) {
      if (callerSignal?.aborted) {
        throw err;
      }
      if (timedOut) {
        lastErr = new ApiHttpError(
          504,
          `300-DPI page PNG stream timed out after ${Math.round(PNG_FETCH_TIMEOUT_MS / 1000)}s (attempt ${attempt}/${PNG_FETCH_MAX_ATTEMPTS}).`
        );
      } else {
        lastErr = err;
      }
      if (attempt < PNG_FETCH_MAX_ATTEMPTS && !(err instanceof ApiHttpError && err.status < 500)) {
        await new Promise<void>((resolve) => {
          globalThis.setTimeout(resolve, 350);
        });
        continue;
      }
      throw lastErr;
    } finally {
      globalThis.clearTimeout(timerId);
      callerSignal?.removeEventListener("abort", onCallerAbort);
    }
  }

  throw lastErr instanceof Error ? lastErr : new ApiHttpError(504, "300-DPI page PNG stream failed.");
}

export function postTriggerArtifactOpticalExtract(
  personaLens: PersonaLensSelection,
  artifactId: string,
  options?: {
    reextractMode?: "NONE_SKIP_DUPLICATE" | "RENORMALIZE_FROM_RAW_CACHE" | "UPGRADE_ENGINE_DELIBERATE";
  }
): Promise<TriggerOpticalExtractionResponseDto> {
  return apiFetchJson<TriggerOpticalExtractionResponseDto>(
    `/api/v1/supply/artifacts/${encodeURIComponent(artifactId)}/extract-optical`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        execution_mode: "INSTANT_DRAIN",
        wait_for_drain: true,
        reextract_mode: options?.reextractMode ?? "NONE_SKIP_DUPLICATE",
      },
    }
  );
}

export function postTriggerTenantOpticalExtract(
  personaLens: PersonaLensSelection,
  options?: {
    executionMode?: BatchExecutionModeCode | "AUTO";
    waitForDrain?: boolean;
    maxJobsCap?: number;
    reextractMode?: "NONE_SKIP_DUPLICATE" | "RENORMALIZE_FROM_RAW_CACHE" | "UPGRADE_ENGINE_DELIBERATE";
    onlyBelowAlgoRev?: number;
  }
): Promise<TriggerOpticalExtractionResponseDto> {
  return apiFetchJson<TriggerOpticalExtractionResponseDto>("/api/v1/supply/extract-optical", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      execution_mode: options?.executionMode ?? "INSTANT_DRAIN",
      wait_for_drain: options?.waitForDrain ?? true,
      max_jobs_cap: options?.maxJobsCap,
      reextract_mode: options?.reextractMode ?? "NONE_SKIP_DUPLICATE",
      only_below_algo_rev: options?.onlyBelowAlgoRev,
    },
  });
}

export function postUnlockArtifactPassphrase(
  personaLens: PersonaLensSelection,
  artifactId: string,
  passphrase: string
): Promise<{
  artifact_id: string;
  unlocked_sanitized_uri: string;
  page_count: number;
}> {
  return apiFetchJson<{
    artifact_id: string;
    unlocked_sanitized_uri: string;
    page_count: number;
  }>(`/api/v1/supply/artifacts/${encodeURIComponent(artifactId)}/unlock-passphrase`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      passphrase,
      wait_for_drain: true,
    },
  });
}

export function fetchSupplyTriageQueue(
  personaLens: PersonaLensSelection,
  batchId?: string | null,
  options?: { includeGreen?: boolean }
): Promise<BatchTriageQueueSnapshotDto> {
  const basePath = batchId
    ? `/api/v1/supply/batches/${encodeURIComponent(batchId)}/triage-queue`
    : "/api/v1/supply/triage-queue";
  const qs = options?.includeGreen === false ? "?include_green=false" : "";
  return apiFetchJson<BatchTriageQueueSnapshotDto>(`${basePath}${qs}`, {
    personaLens,
    requireAuth: true,
  });
}

export function fetchReadyTriagePage(
  personaLens: PersonaLensSelection,
  options?: {
    batchId?: string | null;
    limit?: number;
    offset?: number;
    q?: string;
    status?: "all" | "staged" | "sealed";
    role?: string;
    groupBy?: "family" | "flat";
  }
): Promise<ReadyTriagePageSnapshotDto> {
  const qs = new URLSearchParams();
  if (options?.batchId) {
    qs.set("batch_id", options.batchId);
  }
  qs.set("limit", String(Math.max(1, Math.min(200, Math.floor(options?.limit ?? 50)))));
  qs.set("offset", String(Math.max(0, Math.floor(options?.offset ?? 0))));
  if (options?.q && options.q.trim()) {
    qs.set("q", options.q.trim());
  }
  if (options?.status && options.status !== "all") {
    qs.set("status", options.status);
  }
  if (options?.role && options.role.trim()) {
    qs.set("role", options.role.trim());
  }
  if (options?.groupBy) {
    qs.set("group_by", options.groupBy);
  }
  return apiFetchJson<ReadyTriagePageSnapshotDto>(`/api/v1/supply/triage-queue/ready?${qs.toString()}`, {
    personaLens,
    requireAuth: true,
  });
}

export function postRunCorpusTriage(
  personaLens: PersonaLensSelection,
  options?: {
    batchId?: string | null;
    includeAlreadyTriaged?: boolean;
    maxItems?: number;
    includeGreen?: boolean;
    executionMode?: "AUTO" | "SYNC_WAVE" | "KEDA_ACA_JOB";
  }
): Promise<CorpusTriageRunResponseDto> {
  return apiFetchJson<CorpusTriageRunResponseDto>("/api/v1/supply/corpus-triage/run", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      batch_id: options?.batchId ?? null,
      include_already_triaged: options?.includeAlreadyTriaged ?? false,
      max_items: options?.maxItems ?? 100,
      include_green: options?.includeGreen ?? true,
      execution_mode: options?.executionMode ?? "AUTO",
    },
  });
}

export function postResolveStewardTriage(
  personaLens: PersonaLensSelection,
  payload: {
    resolution_mode: OverlapResolutionModeCode;
    items: Array<{
      job_id: string;
      artifact_id: string;
      extraction_gen: number;
      slices: ProposedArtifactSliceDto[];
    }>;
    expected_family_epochs: Record<string, number>;
    superseded_slice_ids?: string[];
    steward_note?: string;
  }
): Promise<ResolveStewardTriageResponseDto> {
  return apiFetchJson<ResolveStewardTriageResponseDto>("/api/v1/supply/triage/resolve", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export function postAskOrReproposeStewardTriage(
  personaLens: PersonaLensSelection,
  payload: {
    job_id: string;
    steward_instruction: string;
  }
): Promise<StewardTriageAskReproposeResponseDto> {
  return apiFetchJson<StewardTriageAskReproposeResponseDto>("/api/v1/supply/triage/ask-repropose", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export function fetchCohortBarrierStatus(
  personaLens: PersonaLensSelection,
  batchId?: string | null
): Promise<CohortBarrierStatusSnapshotDto> {
  const qs = batchId ? `?batch_id=${encodeURIComponent(batchId)}` : "";
  return apiFetchJson<CohortBarrierStatusSnapshotDto>(`/api/v1/supply/cohort/barrier-status${qs}`, {
    personaLens,
    requireAuth: true,
  });
}

export function postRatifyTenantCohort(
  personaLens: PersonaLensSelection,
  payload: { expectedCohortEtag?: string | null; stewardNote?: string }
): Promise<{
  outcome: CohortRatificationOutcomeDto;
  barrier_status: CohortBarrierStatusSnapshotDto;
}> {
  return apiFetchJson<{
    outcome: CohortRatificationOutcomeDto;
    barrier_status: CohortBarrierStatusSnapshotDto;
  }>("/api/v1/supply/cohort/ratify", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      expected_cohort_etag: payload.expectedCohortEtag ?? undefined,
      steward_note: payload.stewardNote ?? "",
    },
  });
}

export function postRatifySingleBatch(
  personaLens: PersonaLensSelection,
  batchId: string,
  payload: { expectedCohortEtag?: string | null; stewardNote?: string }
): Promise<{
  outcome: CohortRatificationOutcomeDto;
  barrier_status: CohortBarrierStatusSnapshotDto;
}> {
  return apiFetchJson<{
    outcome: CohortRatificationOutcomeDto;
    barrier_status: CohortBarrierStatusSnapshotDto;
  }>(`/api/v1/supply/batches/${encodeURIComponent(batchId)}/ratify`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      expected_cohort_etag: payload.expectedCohortEtag ?? undefined,
      steward_note: payload.stewardNote ?? "",
    },
  });
}

export function postExcludeCorruptJob(
  personaLens: PersonaLensSelection,
  jobId: string,
  reasonCode: string
): Promise<{
  exclusion: JobExclusionOutcomeDto;
  barrier_status: CohortBarrierStatusSnapshotDto;
}> {
  return apiFetchJson<{
    exclusion: JobExclusionOutcomeDto;
    barrier_status: CohortBarrierStatusSnapshotDto;
  }>(`/api/v1/supply/jobs/${encodeURIComponent(jobId)}/exclude`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: { reason_code: reasonCode },
  });
}

export function fetchSupplyOutboxSummary(
  personaLens: PersonaLensSelection,
  limitOrOptions:
    | number
    | { limit?: number; offset?: number; eventType?: string; status?: string; q?: string } = 25
): Promise<OutboxSummarySnapshotDto> {
  const opts = typeof limitOrOptions === "number" ? { limit: limitOrOptions } : limitOrOptions;
  const qs = new URLSearchParams();
  qs.set("limit", String(Math.max(1, Math.min(200, Math.floor(opts.limit ?? 25)))));
  if (opts.offset && opts.offset > 0) {
    qs.set("offset", String(Math.floor(opts.offset)));
  }
  if (opts.eventType && opts.eventType !== "ALL") {
    qs.set("event_type", opts.eventType);
  }
  if (opts.status && opts.status !== "ALL") {
    qs.set("status", opts.status);
  }
  if (opts.q && opts.q.trim()) {
    qs.set("q", opts.q.trim());
  }
  return apiFetchJson<OutboxSummarySnapshotDto>(`/api/v1/supply/outbox/summary?${qs.toString()}`, {
    personaLens,
    requireAuth: true,
  });
}

export function fetchDiscoveryTray(
  personaLens: PersonaLensSelection,
  includeResolvedOrOptions:
    | boolean
    | {
        includeResolved?: boolean;
        limit?: number;
        offset?: number;
        q?: string;
        state?: string;
        connectorId?: string;
      } = false
): Promise<DiscoveryTrayResponseDto> {
  const opts =
    typeof includeResolvedOrOptions === "boolean"
      ? { includeResolved: includeResolvedOrOptions }
      : includeResolvedOrOptions;
  const qs = new URLSearchParams();
  if (opts.includeResolved) {
    qs.set("include_resolved", "true");
  }
  if (opts.limit !== undefined) {
    qs.set("limit", String(Math.max(1, Math.min(500, Math.floor(opts.limit)))));
  }
  if (opts.offset !== undefined && opts.offset > 0) {
    qs.set("offset", String(Math.floor(opts.offset)));
  }
  if (opts.q && opts.q.trim()) {
    qs.set("q", opts.q.trim());
  }
  if (opts.state && opts.state !== "ALL") {
    qs.set("state", opts.state);
  }
  if (opts.connectorId) {
    qs.set("connector_id", opts.connectorId);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<DiscoveryTrayResponseDto>(`/api/v1/supply/discovery/tray${suffix}`, {
    personaLens,
    requireAuth: true,
  });
}

export function postUpsertDiscoveryConnector(
  personaLens: PersonaLensSelection,
  payload: {
    connector_kind: ExternalConnectorKindCode;
    connector_display_name: string;
    remote_scope_locator: string;
    default_artifact_class?: string;
    is_enabled?: boolean;
  }
): Promise<{ connector: ExternalConnectorDto }> {
  return apiFetchJson<{ connector: ExternalConnectorDto }>("/api/v1/supply/discovery/connectors", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export function postPollDiscoveryConnectors(
  personaLens: PersonaLensSelection,
  connectorId?: string | null,
  includeResolved: boolean = false
): Promise<DiscoveryTrayResponseDto & { report: DiscoveryPollRunReportDto }> {
  const payload: Record<string, unknown> = { include_resolved: includeResolved };
  if (connectorId) {
    payload["connector_id"] = connectorId;
  }
  return apiFetchJson<DiscoveryTrayResponseDto & { report: DiscoveryPollRunReportDto }>(
    "/api/v1/supply/discovery/poll",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: payload,
    }
  );
}

export function postAdmitDiscoveryCandidates(
  personaLens: PersonaLensSelection,
  payload: { candidate_ids: string[]; allow_draft_override?: boolean }
): Promise<{ admission: DiscoveryAdmitOutcomeDto }> {
  return apiFetchJson<{ admission: DiscoveryAdmitOutcomeDto }>("/api/v1/supply/discovery/admit", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export function postDismissDiscoveryCandidate(
  personaLens: PersonaLensSelection,
  candidateId: string,
  dismissReason: string
): Promise<{ candidate: DiscoveredExternalCandidateDto }> {
  return apiFetchJson<{ candidate: DiscoveredExternalCandidateDto }>("/api/v1/supply/discovery/dismiss", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: { candidate_id: candidateId, dismiss_reason: dismissReason },
  });
}

export interface LatestSupplyUploadBatchPayload {
  latest_batch_id: string | null;
  snapshot: SupplyBatchProgressSnapshotDto | null;
}

export function fetchLatestSupplyUploadBatch(
  personaLens: PersonaLensSelection
): Promise<LatestSupplyUploadBatchPayload> {
  return apiFetchJson<LatestSupplyUploadBatchPayload>("/api/v1/supply/batches/latest", {
    personaLens,
    requireAuth: true,
  });
}

export type SupplyBatchProgressPollResult =
  | { kind: "NOT_MODIFIED_304"; etag: string }
  | { kind: "DELTA_200"; etag: string; snapshot: SupplyBatchProgressSnapshotDto };

export async function fetchSupplyBatchProgressWithEtag(
  batchId: string,
  options: {
    sinceSeq: number;
    ifNoneMatch: string | null;
    personaLens: PersonaLensSelection;
    signal?: AbortSignal;
  }
): Promise<SupplyBatchProgressPollResult> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = options.personaLens;
  }
  if (options.ifNoneMatch && options.sinceSeq > 0) {
    headers["If-None-Match"] = options.ifNoneMatch;
  }
  const url = `/api/v1/supply/batches/${encodeURIComponent(batchId)}/progress?since_seq=${Math.max(0, Math.floor(options.sinceSeq))}`;
  const resp = await fetch(url, {
    method: "GET",
    credentials: "same-origin",
    headers,
    signal: options.signal,
  });
  if (resp.status === 304) {
    return { kind: "NOT_MODIFIED_304", etag: resp.headers.get("ETag") ?? options.ifNoneMatch ?? "" };
  }
  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback HTTP status
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  const snap = (await resp.json()) as SupplyBatchProgressSnapshotDto;
  return {
    kind: "DELTA_200",
    etag: resp.headers.get("ETag") ?? snap.weak_etag,
    snapshot: snap,
  };
}

export const SUPPLY_BATCH_STARTED_EVENT = "workbench:supply-batch-started";

export function notifySupplyBatchActivityStarted(batchId?: string | null): void {
  publishSupplyBatchStarted(batchId ?? null);
}

export function fetchStationeryStudioOverview(
  personaLens: PersonaLensSelection,
  marketProfileScope: MarketProfileScopeCode = "ALL_MARKETS"
): Promise<StationeryStudioOverviewDto> {
  const qs = `?market_profile_scope=${encodeURIComponent(marketProfileScope)}`;
  return apiFetchJson<StationeryStudioOverviewDto>(`/api/v1/supply/templates/studio${qs}`, {
    personaLens,
    requireAuth: true,
  });
}

export type UploadCorporateTemplateOutcome =
  | { ok: true; data: TemplateUploadSuccessDto }
  | { ok: false; status: number; rejection: TemplateUploadRejectionDetailDto };

export async function postUploadCorporateTemplate(
  personaLens: PersonaLensSelection,
  params: {
    slotRole: TemplateArtifactSlotCode;
    marketProfileScope: MarketProfileScopeCode;
    file: File;
    autoBind?: boolean;
    expectedPackSha256?: string | null;
  }
): Promise<UploadCorporateTemplateOutcome> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
    "Content-Type": "application/octet-stream",
    "X-Template-Slot-Role": params.slotRole,
    // Header values must be Latin-1; the server percent-decodes this.
    "X-Original-Filename": encodeURIComponent(params.file.name),
    "X-Market-Profile-Scope": params.marketProfileScope,
    "X-Auto-Bind": params.autoBind === false ? "false" : "true",
  };
  if (params.expectedPackSha256) {
    headers["X-Expected-Pack-Sha256"] = params.expectedPackSha256;
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }

  const resp = await fetch("/api/v1/supply/templates/upload", {
    method: "POST",
    credentials: "same-origin",
    headers,
    body: params.file,
  });

  if (resp.ok) {
    const data = (await resp.json()) as TemplateUploadSuccessDto;
    return { ok: true, data };
  }

  let parsedErr: unknown = undefined;
  let rejection: TemplateUploadRejectionDetailDto = {
    error_code: `HTTP_${resp.status}`,
    message: `Template upload blocked (HTTP ${resp.status}).`,
    reasons: [`HTTP ${resp.status}`],
    ocr_spend_rupees: 0,
    saved_bytes: 0,
  };
  try {
    const errBody = (await resp.json()) as {
      detail?: string | TemplateUploadRejectionDetailDto;
    };
    parsedErr = errBody;
    if (errBody.detail && typeof errBody.detail === "object") {
      rejection = {
        error_code: errBody.detail.error_code ?? rejection.error_code,
        message: errBody.detail.message ?? rejection.message,
        reasons: Array.isArray(errBody.detail.reasons) ? errBody.detail.reasons : rejection.reasons,
        hidden_anchor_violations: errBody.detail.hidden_anchor_violations,
        check_c8_report: errBody.detail.check_c8_report,
        ocr_spend_rupees: errBody.detail.ocr_spend_rupees ?? 0,
        saved_bytes: errBody.detail.saved_bytes ?? 0,
      };
    } else if (typeof errBody.detail === "string") {
      rejection = {
        ...rejection,
        message: errBody.detail,
        reasons: [errBody.detail],
      };
    }
  } catch {
    // Keep fallback rejection descriptor
  }
  classifyAuthAndRevocationError(resp.status, token, parsedErr, rejection.message);
  return { ok: false, status: resp.status, rejection };
}

export function postBindTemplateSlot(
  personaLens: PersonaLensSelection,
  payload: {
    template_slot_role: TemplateArtifactSlotCode;
    template_asset_id: string | null;
    market_profile_scope: MarketProfileScopeCode;
    expected_pack_sha256?: string | null;
  }
): Promise<{ active_pack: TemplatePackBindingDto }> {
  return apiFetchJson<{ active_pack: TemplatePackBindingDto }>("/api/v1/supply/templates/bind", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export async function downloadStarterTemplateFile(
  personaLens: PersonaLensSelection,
  slotRole: TemplateArtifactSlotCode
): Promise<string> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }
  const resp = await fetch(`/api/v1/supply/templates/starter/${encodeURIComponent(slotRole)}`, {
    method: "GET",
    credentials: "same-origin",
    headers,
  });
  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `Failed to download starter template (HTTP ${resp.status}).`;
    try {
      const errBody = await resp.json();
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback message
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  const ext =
    slotRole === "ISA20_DATASHEET_PAGED_HTML"
      ? ".html"
      : slotRole === "MASTER_SCHEDULE_AND_TQ_XLSX"
        ? ".xlsx"
        : ".docx";
  const fname = `starter_${slotRole.toLowerCase()}${ext}`;
  const blob = await resp.blob();
  const objUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objUrl;
  link.download = fname;
  document.body.appendChild(link);
  link.click();
  link.remove();
  globalThis.setTimeout(() => URL.revokeObjectURL(objUrl), 5_000);
  return fname;
}

export function postRenderStationeryPreview(
  personaLens: PersonaLensSelection,
  params?: {
    marketProfileScope?: MarketProfileScopeCode;
    tagCount?: number;
  }
): Promise<StationeryPreviewRenderDto> {
  return apiFetchJson<StationeryPreviewRenderDto>("/api/v1/supply/templates/preview/render", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      market_profile_scope: params?.marketProfileScope ?? "ALL_MARKETS",
      tag_count: params?.tagCount ?? 30,
    },
  });
}

export async function fetchStationeryPreviewPageBlob(
  personaLens: PersonaLensSelection,
  pageImageUrl: string,
  signal?: AbortSignal
): Promise<Blob> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    Accept: "image/png",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }
  const resp = await fetch(pageImageUrl, {
    method: "GET",
    credentials: "same-origin",
    headers,
    signal,
  });
  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `Failed to load preview page image (HTTP ${resp.status}).`;
    try {
      const errBody = await resp.json();
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback message
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  return resp.blob();
}

export async function downloadStationeryPreviewArtifact(
  personaLens: PersonaLensSelection,
  downloadUrl: string,
  filename: string
): Promise<void> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }
  const resp = await fetch(downloadUrl, {
    method: "GET",
    credentials: "same-origin",
    headers,
  });
  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `Failed to download preview file (HTTP ${resp.status}).`;
    try {
      const errBody = await resp.json();
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback message
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  const blob = await resp.blob();
  const objUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  globalThis.setTimeout(() => URL.revokeObjectURL(objUrl), 5_000);
}

export function fetchCompilerFamiliesOverview(
  personaLens: PersonaLensSelection,
  options?: {
    morphology?: string;
    tier?: string;
    q?: string;
  }
): Promise<CompilerFamiliesListResponseDto> {
  const qs = new URLSearchParams();
  if (options?.morphology && options.morphology !== "ALL") {
    qs.set("morphology", options.morphology);
  }
  if (options?.tier && options.tier !== "ALL") {
    qs.set("tier", options.tier);
  }
  if (options?.q && options.q.trim()) {
    qs.set("q", options.q.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<CompilerFamiliesListResponseDto>(`/api/v1/supply/compiler/families${suffix}`, {
    personaLens,
    requireAuth: true,
  });
}

export function fetchCompiledFamilyDetail(
  personaLens: PersonaLensSelection,
  familyCode: string,
  partition: string = "ROOT"
): Promise<{ detail: CompiledFamilyExplorerDetailDto }> {
  const qs = `?partition=${encodeURIComponent(partition)}`;
  return apiFetchJson<{ detail: CompiledFamilyExplorerDetailDto }>(
    `/api/v1/supply/compiler/families/${encodeURIComponent(familyCode)}${qs}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function postRunSupplyCompiler(
  personaLens: PersonaLensSelection,
  options?: {
    bootstrapIfEmpty?: boolean;
    forceReextractActiveSlices?: boolean;
    maxOutboxEvents?: number;
  }
): Promise<{
  report: CompilerDrainRunReportDto;
  workspace: RollingBuildWorkspaceSummaryDto;
  archetype_counts: Record<string, number>;
}> {
  return apiFetchJson<{
    report: CompilerDrainRunReportDto;
    workspace: RollingBuildWorkspaceSummaryDto;
    archetype_counts: Record<string, number>;
  }>("/api/v1/supply/compiler/run", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      bootstrap_if_empty: options?.bootstrapIfEmpty ?? true,
      force_reextract_active_slices: options?.forceReextractActiveSlices ?? false,
      max_outbox_events: options?.maxOutboxEvents ?? 500,
    },
  });
}

export function postDecodeFamilyModelCode(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    partition?: string;
    modelCode?: string;
    assignment?: Record<string, string>;
    expectedModelCode?: string;
  }
): Promise<DecodeModelCodeResponseDto> {
  const qs = `?partition=${encodeURIComponent(params.partition ?? "ROOT")}`;
  return apiFetchJson<DecodeModelCodeResponseDto>(
    `/api/v1/supply/compiler/families/${encodeURIComponent(params.familyCode)}/decode-code${qs}`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        model_code: params.modelCode,
        assignment: params.assignment,
        expected_model_code: params.expectedModelCode,
      },
    }
  );
}

export function postEvaluateFamilyOemDuty(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    partition?: string;
    pressureBarG: string;
    tempC: string;
    sg?: string;
    hazardousAreaRequired: boolean;
  }
): Promise<EvaluateOemDutyResponseDto> {
  const qs = `?partition=${encodeURIComponent(params.partition ?? "ROOT")}`;
  return apiFetchJson<EvaluateOemDutyResponseDto>(
    `/api/v1/supply/compiler/families/${encodeURIComponent(params.familyCode)}/evaluate-oem${qs}`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        pressure_bar_g: params.pressureBarG,
        temp_c: params.tempC,
        sg: params.sg && params.sg.trim() !== "" ? params.sg.trim() : null,
        hazardous_area_required: params.hazardousAreaRequired,
      },
    }
  );
}

export function fetchCompilerConflictTickets(
  personaLens: PersonaLensSelection,
  onlyOpen: boolean = false
): Promise<{ conflicts: ReconciliationConflictTicketDto[] }> {
  const qs = onlyOpen ? "?only_open=true" : "";
  return apiFetchJson<{ conflicts: ReconciliationConflictTicketDto[] }>(
    `/api/v1/supply/compiler/conflicts${qs}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function fetchSafetyStudioOverview(
  personaLens: PersonaLensSelection,
  evalDateIso?: string
): Promise<SafetyStudioOverviewDto> {
  const qs = evalDateIso ? `?eval_date=${encodeURIComponent(evalDateIso)}` : "";
  return apiFetchJson<SafetyStudioOverviewDto>(`/api/v1/supply/compiler/safety/overview${qs}`, {
    personaLens,
    requireAuth: true,
  });
}

export function postRatifySafetyPacks(
  personaLens: PersonaLensSelection,
  params?: { packCodes?: string[]; rationale?: string }
): Promise<RatifySafetyPacksResponseDto> {
  return apiFetchJson<RatifySafetyPacksResponseDto>("/api/v1/supply/compiler/safety/ratify-packs", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      pack_codes: params?.packCodes ?? undefined,
      rationale: params?.rationale ?? undefined,
    },
  });
}

export function postPinHydrotestDivisor(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    scopeTupleKey: string;
    testToMawpDivisor: string;
    premiseBboxSha256: string;
    rationale: string;
    overridePMaxBarG?: string | null;
  }
): Promise<PinHydrotestDivisorResponseDto> {
  return apiFetchJson<PinHydrotestDivisorResponseDto>("/api/v1/supply/compiler/safety/pin-divisor", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      scope_tuple_key: params.scopeTupleKey,
      test_to_mawp_divisor: params.testToMawpDivisor,
      premise_bbox_sha256: params.premiseBboxSha256,
      rationale: params.rationale,
      override_p_max_bar_g: params.overridePMaxBarG ?? null,
    },
  });
}

export function postResolveSafetyConflict(
  personaLens: PersonaLensSelection,
  params: {
    ticketId: string;
    chosenTMaxC?: string | null;
    rationale: string;
  }
): Promise<ResolveSafetyConflictResponseDto> {
  return apiFetchJson<ResolveSafetyConflictResponseDto>("/api/v1/supply/compiler/safety/resolve-conflict", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      ticket_id: params.ticketId,
      chosen_t_max_c: params.chosenTMaxC ?? null,
      rationale: params.rationale,
    },
  });
}

export function postUpsertStatutoryCertificate(
  personaLens: PersonaLensSelection,
  params: {
    certNumber: string;
    jurisdictionCode: string;
    issuingNotifiedBody: string;
    validFromDate: string;
    validUntilDate?: string | null;
    lifecycleStatus?: string;
    coveredFamilies: string[];
    scopeSummary?: string;
  }
): Promise<UpsertStatutoryCertificateResponseDto> {
  return apiFetchJson<UpsertStatutoryCertificateResponseDto>("/api/v1/supply/compiler/safety/certificates", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      cert_number: params.certNumber,
      jurisdiction_code: params.jurisdictionCode,
      issuing_notified_body: params.issuingNotifiedBody,
      valid_from_date: params.validFromDate,
      valid_until_date: params.validUntilDate ?? null,
      lifecycle_status: params.lifecycleStatus ?? "ACTIVE",
      covered_families: params.coveredFamilies,
      scope_summary: params.scopeSummary ?? "",
    },
  });
}

export function postEvaluateSafetyWhatIf(
  personaLens: PersonaLensSelection,
  payload: Record<string, unknown>
): Promise<SafetyWhatIfResponseDto> {
  return apiFetchJson<SafetyWhatIfResponseDto>("/api/v1/supply/compiler/safety/what-if", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: payload,
  });
}

export const EPOCH_UPDATED_EVENT = "workbench:epoch-updated";

export function notifyEpochUpdated(epochCode?: string | null): void {
  publishEpochUpdated(epochCode ?? null);
}

export function fetchPreferencesStudioOverview(
  personaLens: PersonaLensSelection,
  options?: { familyCode?: string; partition?: string }
): Promise<PreferencesStudioOverviewDto> {
  const qs = new URLSearchParams();
  if (options?.familyCode && options.familyCode.trim()) {
    qs.set("family_code", options.familyCode.trim());
  }
  if (options?.partition && options.partition.trim()) {
    qs.set("partition", options.partition.trim());
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<PreferencesStudioOverviewDto>(
    `/api/v1/supply/compiler/preferences/overview${suffix}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function postUpdateMaterialCostTier(
  personaLens: PersonaLensSelection,
  params: {
    materialCode: string;
    costProxyRank: number;
    materialLexorank?: string | null;
    leadTimeTier?: string | null;
    v2MaterialMultiplierKey?: string | null;
    rationale?: string;
  }
): Promise<UpdateMaterialCostTierResponseDto> {
  return apiFetchJson<UpdateMaterialCostTierResponseDto>(
    "/api/v1/supply/compiler/preferences/material-rank",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        material_code: params.materialCode,
        cost_proxy_rank: params.costProxyRank,
        material_lexorank: params.materialLexorank ?? null,
        lead_time_tier: params.leadTimeTier ?? null,
        v2_material_multiplier_key: params.v2MaterialMultiplierKey ?? null,
        rationale: params.rationale ?? undefined,
      },
    }
  );
}

export function postUpdateSlotOptionPreference(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    variantPartitionKey?: string;
    slotId: string;
    optionCodeToken: string;
    costProxyRank: number;
    optionLexorank?: string | null;
    skuCostCode?: string | null;
    adderFormulaHookId?: string | null;
    leadTimeTier?: string | null;
    rationale?: string;
  }
): Promise<UpdateSlotOptionPreferenceResponseDto> {
  return apiFetchJson<UpdateSlotOptionPreferenceResponseDto>(
    "/api/v1/supply/compiler/preferences/slot-rank",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        variant_partition_key: params.variantPartitionKey ?? "ROOT",
        slot_id: params.slotId,
        option_code_token: params.optionCodeToken,
        cost_proxy_rank: params.costProxyRank,
        option_lexorank: params.optionLexorank ?? null,
        sku_cost_code: params.skuCostCode ?? null,
        adder_formula_hook_id: params.adderFormulaHookId ?? null,
        lead_time_tier: params.leadTimeTier ?? null,
        rationale: params.rationale ?? undefined,
      },
    }
  );
}

export function postEvaluatePreferencesWhatIf(
  personaLens: PersonaLensSelection,
  payload: Record<string, unknown>
): Promise<PreferencesWhatIfResponseDto> {
  return apiFetchJson<PreferencesWhatIfResponseDto>(
    "/api/v1/supply/compiler/preferences/what-if",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: payload,
    }
  );
}

export function fetchEpochReleaseOverview(
  personaLens: PersonaLensSelection
): Promise<EpochReleaseOverviewDto> {
  return apiFetchJson<EpochReleaseOverviewDto>("/api/v1/supply/compiler/release/overview", {
    personaLens,
    requireAuth: true,
  });
}

export function postQuarantineGraphicHolds(
  personaLens: PersonaLensSelection,
  rationale?: string
): Promise<{
  quarantine_receipt: QuarantineGraphicHoldsReceiptDto;
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    quarantine_receipt: QuarantineGraphicHoldsReceiptDto;
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/quarantine-graphic-holds", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: { rationale: rationale ?? undefined },
  });
}

export function postResolveStewardGrammarConflict(
  personaLens: PersonaLensSelection,
  params: { ticketId: string; rationale?: string }
): Promise<{
  resolved_receipt: ResolveStewardGrammarConflictReceiptDto;
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    resolved_receipt: ResolveStewardGrammarConflictReceiptDto;
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/resolve-grammar-conflict", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      ticket_id: params.ticketId,
      rationale: params.rationale ?? undefined,
    },
  });
}

export function postVerifyCandidateBuild(
  personaLens: PersonaLensSelection
): Promise<EpochReleaseOverviewDto> {
  return apiFetchJson<EpochReleaseOverviewDto>("/api/v1/supply/compiler/release/verify", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {},
  });
}

export function postCosignSafetyApprover(
  personaLens: PersonaLensSelection,
  rationale?: string
): Promise<{
  cosign_receipt: { cosign: SafetyCosignRecordDto; merkle_root_sha256: string };
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    cosign_receipt: { cosign: SafetyCosignRecordDto; merkle_root_sha256: string };
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/cosign-safety", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: { rationale: rationale ?? undefined },
  });
}

export function postSealBaselineEpoch(
  personaLens: PersonaLensSelection,
  params?: { epochCode?: string | null; rationale?: string }
): Promise<{
  seal_receipt: EpochSealReceiptDto;
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    seal_receipt: EpochSealReceiptDto;
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/seal-epoch", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      epoch_code: params?.epochCode ?? null,
      rationale: params?.rationale ?? undefined,
    },
  });
}

export function fetchPrecedentsInboxOverview(
  personaLens: PersonaLensSelection
): Promise<PrecedentInboxOverviewDto> {
  return apiFetchJson<PrecedentInboxOverviewDto>("/api/v1/supply/compiler/precedents/overview", {
    personaLens,
    requireAuth: true,
  });
}

export function postRunDev55PrecedentMiner(
  personaLens: PersonaLensSelection
): Promise<{ mining_run: PrecedentMiningRunDto; overview: PrecedentInboxOverviewDto }> {
  return apiFetchJson<{ mining_run: PrecedentMiningRunDto; overview: PrecedentInboxOverviewDto }>(
    "/api/v1/supply/compiler/precedents/mine",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {},
    }
  );
}

export function postReviewDialectCandidate(
  personaLens: PersonaLensSelection,
  params: { dialectCandidateId: string; decision: "RATIFIED_FOR_CANARY" | "REJECTED_BY_STEWARD"; rationale?: string }
): Promise<{
  review_receipt: { dialect_candidate_id: string; review_status: string; worm_event_id: string | null };
  overview: PrecedentInboxOverviewDto;
}> {
  return apiFetchJson<{
    review_receipt: { dialect_candidate_id: string; review_status: string; worm_event_id: string | null };
    overview: PrecedentInboxOverviewDto;
  }>("/api/v1/supply/compiler/precedents/dialect/review", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      dialect_candidate_id: params.dialectCandidateId,
      decision: params.decision,
      rationale: params.rationale ?? undefined,
    },
  });
}

export function postResolveBrochureGapTicket(
  personaLens: PersonaLensSelection,
  params: { gapTicketId: string; disposition: string; resolutionNote?: string }
): Promise<{
  gap_receipt: { gap_ticket_id: string; resolution_disposition: string; worm_event_id: string | null };
  overview: PrecedentInboxOverviewDto;
}> {
  return apiFetchJson<{
    gap_receipt: { gap_ticket_id: string; resolution_disposition: string; worm_event_id: string | null };
    overview: PrecedentInboxOverviewDto;
  }>("/api/v1/supply/compiler/precedents/gap/resolve", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      gap_ticket_id: params.gapTicketId,
      disposition: params.disposition,
      resolution_note: params.resolutionNote ?? undefined,
    },
  });
}

export function postRebaseShiftedAnchors(
  personaLens: PersonaLensSelection,
  params?: { familyCode?: string }
): Promise<{ rebase_report: AnchorShiftRebaseReportDto; overview: PrecedentInboxOverviewDto }> {
  return apiFetchJson<{ rebase_report: AnchorShiftRebaseReportDto; overview: PrecedentInboxOverviewDto }>(
    "/api/v1/supply/compiler/precedents/rebase-anchors",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params?.familyCode ?? "",
      },
    }
  );
}

export function postRunAirlockedCanary(
  personaLens: PersonaLensSelection,
  canaryMode: "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM" | "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC" = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM"
): Promise<{ canary_receipt: CanaryEvaluationReceiptDto; overview: EpochReleaseOverviewDto }> {
  return apiFetchJson<{ canary_receipt: CanaryEvaluationReceiptDto; overview: EpochReleaseOverviewDto }>(
    "/api/v1/supply/compiler/release/run-canary",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: { canary_mode: canaryMode },
    }
  );
}

export function postPromoteCanaryEpoch(
  personaLens: PersonaLensSelection,
  params?: {
    epochCode?: string | null;
    canaryMode?: "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM" | "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC";
    rationale?: string;
  }
): Promise<{
  seal_receipt: EpochSealReceiptDto;
  canary_receipt: CanaryEvaluationReceiptDto;
  promoted_dialect_synonym_count: number;
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    seal_receipt: EpochSealReceiptDto;
    canary_receipt: CanaryEvaluationReceiptDto;
    promoted_dialect_synonym_count: number;
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/promote-canary-epoch", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      epoch_code: params?.epochCode ?? null,
      canary_mode: params?.canaryMode ?? "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
      rationale: params?.rationale ?? undefined,
    },
  });
}

export function postToggleFamilyHoldback(
  personaLens: PersonaLensSelection,
  params: { familyCode: string; variantPartitionKey?: string; holdBackToPriorEpoch: boolean }
): Promise<{
  holdback_receipt: { family_code: string; disposition: string; held_back_to_prior_epoch: boolean };
  overview: EpochReleaseOverviewDto;
}> {
  return apiFetchJson<{
    holdback_receipt: { family_code: string; disposition: string; held_back_to_prior_epoch: boolean };
    overview: EpochReleaseOverviewDto;
  }>("/api/v1/supply/compiler/release/family-holdback", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      variant_partition_key: params.variantPartitionKey ?? "ROOT",
      hold_back_to_prior_epoch: params.holdBackToPriorEpoch,
    },
  });
}

export function postEmergencySafetyHotfixFork(
  personaLens: PersonaLensSelection,
  params: { familyCode: string; scopeTupleKey?: string; testToMawpDivisor: string; rationale?: string }
): Promise<{ hotfix_receipt: EmergencyHotfixForkReceiptDto; overview: EpochReleaseOverviewDto }> {
  return apiFetchJson<{ hotfix_receipt: EmergencyHotfixForkReceiptDto; overview: EpochReleaseOverviewDto }>(
    "/api/v1/supply/compiler/release/emergency-hotfix-fork",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        scope_tuple_key: params.scopeTupleKey ?? "ALL_SCOPES",
        test_to_mawp_divisor: params.testToMawpDivisor,
        rationale: params.rationale ?? undefined,
      },
    }
  );
}

export function fetchModelResidencyOverview(
  personaLens: PersonaLensSelection
): Promise<ModelResidencyOverviewDto> {
  return apiFetchJson<ModelResidencyOverviewDto>("/api/v1/supply/guild/residency/overview", {
    personaLens,
    requireAuth: true,
  });
}

export function postModelResidencySelfTest(
  personaLens: PersonaLensSelection
): Promise<ModelResidencySelfTestDto> {
  return apiFetchJson<ModelResidencySelfTestDto>("/api/v1/supply/guild/residency/self-test", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {},
  });
}

export function fetchGuildStudioOverview(
  personaLens: PersonaLensSelection
): Promise<GuildStudioOverviewDto> {
  return apiFetchJson<GuildStudioOverviewDto>("/api/v1/supply/guild/overview", {
    personaLens,
    requireAuth: true,
  });
}

export function postSimulateCadAndPadTiler(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    ccMm: string;
    valveSlotToken: string;
    alarmSetpointsMm: string[];
  }
): Promise<CadAndPadSimulationDto> {
  return apiFetchJson<CadAndPadSimulationDto>("/api/v1/supply/guild/cad/simulate", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      cc_mm: params.ccMm,
      valve_slot_token: params.valveSlotToken,
      alarm_setpoints_mm: params.alarmSetpointsMm,
    },
  });
}

export function postConfirmCrossSliceJoin(
  personaLens: PersonaLensSelection,
  params: { hostFamilyCode: string; targetFamilyCode: string; linkMode?: string }
): Promise<{ confirmed_edge: Record<string, unknown>; overview: GuildStudioOverviewDto }> {
  return apiFetchJson<{ confirmed_edge: Record<string, unknown>; overview: GuildStudioOverviewDto }>(
    "/api/v1/supply/guild/joins/confirm",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        host_family_code: params.hostFamilyCode,
        target_family_code: params.targetFamilyCode,
        link_mode: params.linkMode ?? "G1_INLINE_SUBGRAMMAR_GRAFT",
      },
    }
  );
}

export function postCosignFamilySafetyEnvelope(
  personaLens: PersonaLensSelection,
  params: { familyCode: string; variantPartitionKey?: string }
): Promise<{ approval: Record<string, unknown>; overview: GuildStudioOverviewDto }> {
  return apiFetchJson<{ approval: Record<string, unknown>; overview: GuildStudioOverviewDto }>(
    "/api/v1/supply/guild/safety-envelope/cosign",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        variant_partition_key: params.variantPartitionKey ?? "ROOT",
      },
    }
  );
}

export function fetchOverlayRebaseReceipts(
  personaLens: PersonaLensSelection,
  buildId: string,
  verdict?: string
): Promise<{ build_id: string; receipts: OverlayRebaseReceiptViewDto[] }> {
  const qs = new URLSearchParams({ build_id: buildId });
  if (verdict) {
    qs.set("verdict", verdict);
  }
  return apiFetchJson<{ build_id: string; receipts: OverlayRebaseReceiptViewDto[] }>(
    `/api/v1/supply/studio/overlays/rebase-receipts?${qs.toString()}`,
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function postPromotePrecedentBackfillEpoch(
  personaLens: PersonaLensSelection,
  epochCode: string
): Promise<{
  consumer_group?: string;
  salted_backfill_delta_kind?: string;
  ocr_reextraction_spend_micro_inr?: number;
  overview: GuildStudioOverviewDto;
}> {
  return apiFetchJson<{
    consumer_group?: string;
    salted_backfill_delta_kind?: string;
    ocr_reextraction_spend_micro_inr?: number;
    overview: GuildStudioOverviewDto;
  }>("/api/v1/supply/guild/precedent-backfill/promote", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: { epoch_code: epochCode },
  });
}

export function postEvaluateCustomEngineeringSandbox(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    requestedFeature: string;
    substrateToken: string;
    operatingTempC: string;
    hasRatifiedRndSignoff?: boolean;
  }
): Promise<CustomEngineeringSandboxEvalDto> {
  return apiFetchJson<CustomEngineeringSandboxEvalDto>(
    "/api/v1/supply/guild/custom-engineering-sandbox/evaluate",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        requested_feature: params.requestedFeature,
        substrate_token: params.substrateToken,
        operating_temp_c: params.operatingTempC,
        has_ratified_rnd_signoff: params.hasRatifiedRndSignoff ?? false,
      },
    }
  );
}

export function postSignCustomEngineeringRndHold(
  personaLens: PersonaLensSelection,
  params: { familyCode: string; rationale?: string }
): Promise<{ signoff: Record<string, unknown> }> {
  return apiFetchJson<{ signoff: Record<string, unknown> }>(
    "/api/v1/supply/guild/custom-engineering-sandbox/sign-rnd-hold",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        rationale: params.rationale ?? "R&D feasibility verified for invited custom execution.",
      },
    }
  );
}

// RAM-only ClientReferencePack Weak-ETag cache (0 browser storage, FG-15 compliant)
let ramReferencePackCache: {
  etag: string;
  data: ActiveReferencePackResponseDto;
} | null = null;

export async function fetchActiveReferencePackWithEtag(
  personaLens: PersonaLensSelection
): Promise<{ httpStatus: 200 | 304; data: ActiveReferencePackResponseDto }> {
  const token = getInMemoryAccessToken();
  if (!token && !hasActiveWorkbenchAuth()) {
    throw new ApiHttpError(401, "Not signed in.");
  }
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": CSRF_REQUESTED_WITH_VALUE,
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (personaLens !== "ALL") {
    headers["X-Active-Role-Filter"] = personaLens;
  }
  if (ramReferencePackCache?.etag) {
    headers["If-None-Match"] = ramReferencePackCache.etag;
  }
  const resp = await fetch("/api/v1/supply/reference-pack/active", {
    method: "GET",
    credentials: "same-origin",
    headers,
  });
  if (resp.status === 304 && ramReferencePackCache) {
    return { httpStatus: 304, data: ramReferencePackCache.data };
  }
  if (!resp.ok) {
    let parsedErr: unknown = undefined;
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      parsedErr = errBody;
      detail = extractApiErrorMessage(errBody, detail);
    } catch {
      // Keep fallback HTTP status
    }
    classifyAuthAndRevocationError(resp.status, token, parsedErr, detail);
    throw new ApiHttpError(resp.status, detail, { detailPayload: parsedErr });
  }
  const data = (await resp.json()) as ActiveReferencePackResponseDto;
  const etag = resp.headers.get("ETag") ?? data.envelope.weak_etag;
  ramReferencePackCache = { etag, data };
  return { httpStatus: 200, data };
}

export function postSolveReferenceDesk(
  personaLens: PersonaLensSelection,
  params: {
    query: string;
    modeStrictRfq?: boolean;
    marketChannelCode?: string;
    consultantCode?: string | null;
    buyerAccountCode?: string | null;
    brownfieldIntent?: string;
    hazardousArea?: boolean;
    steamOrBoiler?: boolean;
  }
): Promise<ReferenceDeskSolveResponseDto> {
  return apiFetchJson<ReferenceDeskSolveResponseDto>("/api/v1/supply/reference-desk/solve", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      query: params.query,
      mode_strict_rfq: params.modeStrictRfq ?? true,
      market_channel_code: params.marketChannelCode ?? "DOMESTIC_INDIA",
      consultant_code: params.consultantCode ?? null,
      buyer_account_code: params.buyerAccountCode ?? null,
      brownfield_intent: params.brownfieldIntent ?? "FULL_INSTRUMENT_REPLACEMENT",
      hazardous_area: params.hazardousArea ?? false,
      steam_or_boiler: params.steamOrBoiler ?? false,
    },
  });
}

export function postBuildReferenceSnippet(
  personaLens: PersonaLensSelection,
  params: {
    verdictLevel: string;
    solvedModelSummary: string;
    citedBrochurePages: string[];
  }
): Promise<{ snippet: string }> {
  return apiFetchJson<{ snippet: string }>("/api/v1/supply/reference-desk/snippet", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      verdict_level: params.verdictLevel,
      solved_model_summary: params.solvedModelSummary,
      cited_brochure_pages: params.citedBrochurePages,
    },
  });
}

export function postCreateManualDraftFromReference(
  personaLens: PersonaLensSelection,
  params: {
    rootEnquiryId?: string;
    lineItems: Array<Record<string, unknown>>;
    marketChannelCode?: string;
  }
): Promise<{ draft: ManualQuoteDraftDto }> {
  return apiFetchJson<{ draft: ManualQuoteDraftDto }>("/api/v1/quotes/manual-draft-from-reference", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      root_enquiry_id: params.rootEnquiryId ?? "",
      line_items: params.lineItems,
      market_channel_code: params.marketChannelCode ?? "DOMESTIC_INDIA",
    },
  });
}

export function fetchManualQuoteDrafts(
  personaLens: PersonaLensSelection
): Promise<{ drafts: ManualQuoteDraftDto[]; commercial_overrides_masked?: boolean }> {
  return apiFetchJson<{ drafts: ManualQuoteDraftDto[]; commercial_overrides_masked?: boolean }>(
    "/api/v1/quotes/drafts",
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function postOverrideAndSettleQuoteDraft(
  personaLens: PersonaLensSelection,
  draftQuoteId: string,
  params: {
    reasonChip: string;
    familyCode: string;
    overrideSummary: string;
    targetPromotionScope?: string | null;
    partnerCode?: string | null;
    targetStage?: string;
  }
): Promise<{
  draft: ManualQuoteDraftDto;
  auto_inserted_deviation_clause: string | null;
  staged_nomination: FieldRuleNominationDto | null;
}> {
  return apiFetchJson<{
    draft: ManualQuoteDraftDto;
    auto_inserted_deviation_clause: string | null;
    staged_nomination: FieldRuleNominationDto | null;
  }>(`/api/v1/quotes/drafts/${encodeURIComponent(draftQuoteId)}/override-and-settle`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      reason_chip: params.reasonChip,
      family_code: params.familyCode,
      override_summary: params.overrideSummary,
      target_promotion_scope: params.targetPromotionScope ?? null,
      partner_code: params.partnerCode ?? null,
      target_stage: params.targetStage ?? "STAGE_S8_ISSUED_WORM",
    },
  });
}

export function postSubmitCatalogFeedbackNote(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    feedbackKind: string;
    noteSummary: string;
    deepLinkStateHash?: string | null;
  }
): Promise<{ feedback_note: CatalogFeedbackNoteDto }> {
  return apiFetchJson<{ feedback_note: CatalogFeedbackNoteDto }>("/api/v1/supply/feedback-notes", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      feedback_kind: params.feedbackKind,
      note_summary: params.noteSummary,
      deep_link_state_hash: params.deepLinkStateHash ?? null,
    },
  });
}

export function fetchSupplyStudioGovernanceOverview(
  personaLens: PersonaLensSelection
): Promise<SupplyStudioGovernanceOverviewDto> {
  return apiFetchJson<SupplyStudioGovernanceOverviewDto>("/api/v1/supply/studio/overview", {
    personaLens,
    requireAuth: true,
  });
}

export function postCopilotDraftRulePills(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    instruction: string;
    closedSlotDomains?: Record<string, string[]>;
  }
): Promise<{
  pill: RuleSentencePillProjectionDto;
  witnesses: RuleBoundaryWitnessCaseDto[];
}> {
  return apiFetchJson<{
    pill: RuleSentencePillProjectionDto;
    witnesses: RuleBoundaryWitnessCaseDto[];
  }>("/api/v1/supply/studio/copilot/draft-pills", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      instruction: params.instruction,
      closed_slot_domains: params.closedSlotDomains,
    },
  });
}

export function postStageStewardRuleOverlay(
  personaLens: PersonaLensSelection,
  params: {
    pill: RuleSentencePillProjectionDto;
    authoredViaMode?: string;
    humanWitnessConfirmed: boolean;
  }
): Promise<{
  overlay: PendingOrActiveStewardOverlayDto;
  authoring_receipt: Record<string, unknown>;
  overview: SupplyStudioGovernanceOverviewDto;
}> {
  return apiFetchJson<{
    overlay: PendingOrActiveStewardOverlayDto;
    authoring_receipt: Record<string, unknown>;
    overview: SupplyStudioGovernanceOverviewDto;
  }>("/api/v1/supply/studio/rules/stage", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      pill: params.pill,
      authored_via_mode: params.authoredViaMode ?? "DIRECT_PILL_BUILDER_RS0",
      human_witness_confirmed: params.humanWitnessConfirmed,
    },
  });
}

export function postCountersignPendingSafetyOverlay(
  personaLens: PersonaLensSelection,
  overlayId: string
): Promise<{
  overlay: PendingOrActiveStewardOverlayDto;
  overview: SupplyStudioGovernanceOverviewDto;
}> {
  return apiFetchJson<{
    overlay: PendingOrActiveStewardOverlayDto;
    overview: SupplyStudioGovernanceOverviewDto;
  }>(`/api/v1/supply/studio/rules/${encodeURIComponent(overlayId)}/countersign`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {},
  });
}

export function postPromoteFieldNomination(
  personaLens: PersonaLensSelection,
  nominationId: string,
  params: { targetScope: string; partnerCode?: string | null }
): Promise<{
  nomination: FieldRuleNominationDto;
  overview: SupplyStudioGovernanceOverviewDto;
}> {
  return apiFetchJson<{
    nomination: FieldRuleNominationDto;
    overview: SupplyStudioGovernanceOverviewDto;
  }>(`/api/v1/supply/studio/nominations/${encodeURIComponent(nominationId)}/promote`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      target_scope: params.targetScope,
      partner_code: params.partnerCode ?? null,
    },
  });
}

export function postSealThreeLaneEpoch(
  personaLens: PersonaLensSelection,
  params: {
    sealEventKind?: "PROMOTE_NEW_EPOCH" | "EMERGENCY_REVOKE_HALT";
    isEmergencyRevocationOrHotfix?: boolean;
    isMonotoneSafetyTighteningOnly?: boolean;
    safetyOrEscapeDrgChanged?: boolean;
    lane2Action?: "AUTO" | "STAGE_PROPOSAL" | "COUNTERSIGN_AND_SEAL";
    expectedCandidateStateSha256?: string | null;
    rationale?: string;
  }
): Promise<{
  status?: string;
  seal?: Record<string, unknown>;
  pending_proposal?: import("../types/api").PendingEpochPromotionProposalDto | null;
  overview: SupplyStudioGovernanceOverviewDto;
}> {
  return apiFetchJson<{
    status?: string;
    seal?: Record<string, unknown>;
    pending_proposal?: import("../types/api").PendingEpochPromotionProposalDto | null;
    overview: SupplyStudioGovernanceOverviewDto;
  }>("/api/v1/supply/studio/release/seal-three-lane", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      seal_event_kind: params.sealEventKind ?? "PROMOTE_NEW_EPOCH",
      is_emergency_revocation_or_hotfix: params.isEmergencyRevocationOrHotfix ?? false,
      is_monotone_safety_tightening_only: params.isMonotoneSafetyTighteningOnly ?? false,
      safety_or_escape_drg_changed: params.safetyOrEscapeDrgChanged ?? false,
      lane2_action: params.lane2Action ?? "AUTO",
      expected_candidate_state_sha256: params.expectedCandidateStateSha256 ?? undefined,
      ...(params.rationale ? { rationale: params.rationale } : {}),
    },
  });
}

export function fetchSupplyClosureOverview(
  personaLens: PersonaLensSelection
): Promise<import("../types/api").SupplyClosureOverviewDto> {
  return apiFetchJson<import("../types/api").SupplyClosureOverviewDto>(
    "/api/v1/supply/closure/overview",
    {
      personaLens,
      requireAuth: true,
    }
  );
}

export function postWarmRingRollback(
  personaLens: PersonaLensSelection,
  params: {
    targetEpochId: string;
    emergencySafetyBrake?: boolean;
    lane2Action?: "AUTO" | "STAGE_PROPOSAL" | "COUNTERSIGN_AND_ROLLBACK";
  }
): Promise<{
  status?: string;
  allowed: boolean;
  required_lane: string;
  new_activation_seq?: number;
  elapsed_ms?: number;
  pending_rollback_proposal?: import("../types/api").PendingWarmRollbackProposalDto | null;
}> {
  return apiFetchJson<{
    status?: string;
    allowed: boolean;
    required_lane: string;
    new_activation_seq?: number;
    elapsed_ms?: number;
    pending_rollback_proposal?: import("../types/api").PendingWarmRollbackProposalDto | null;
  }>("/api/v1/supply/closure/warm-ring/rollback", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      target_epoch_id: params.targetEpochId,
      emergency_safety_brake: params.emergencySafetyBrake ?? false,
      lane2_action: params.lane2Action ?? "AUTO",
    },
  });
}

export function postKeyringTransition(
  personaLens: PersonaLensSelection,
  params: { keyId: string; newState: string }
): Promise<{ key_id: string; lifecycle_state: string; environment_issuer_id: string }> {
  return apiFetchJson<{ key_id: string; lifecycle_state: string; environment_issuer_id: string }>(
    "/api/v1/supply/closure/keyring/transition",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        key_id: params.keyId,
        new_state: params.newState,
      },
    }
  );
}

export function postFinOpsEnvelopeTopUp(
  personaLens: PersonaLensSelection,
  params: { newMonthlyCeilingMicroInr: number; reason: string }
): Promise<{
  previous_monthly_ceiling_micro_inr: number;
  new_monthly_ceiling_micro_inr: number;
  worm_chain_seq: number | null;
}> {
  return apiFetchJson<{
    previous_monthly_ceiling_micro_inr: number;
    new_monthly_ceiling_micro_inr: number;
    worm_chain_seq: number | null;
  }>("/api/v1/supply/closure/finops/top-up", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      new_monthly_ceiling_micro_inr: params.newMonthlyCeilingMicroInr,
      reason: params.reason,
    },
  });
}

export function postEvaluateQuoteCommitFence(
  personaLens: PersonaLensSelection,
  params: {
    quotePinnedActivationSeq: number;
    lines: Array<{
      line_number: number;
      tag_number: string;
      family_code: string;
      selected_option_tokens: string[];
    }>;
  }
): Promise<import("../types/api").QuoteCommitFenceVerdictDto> {
  return apiFetchJson<import("../types/api").QuoteCommitFenceVerdictDto>(
    "/api/v1/supply/closure/quotes/commit-fence",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        quote_pinned_activation_seq: params.quotePinnedActivationSeq,
        lines: params.lines,
      },
    }
  );
}

export function postOnboardTenant(
  personaLens: PersonaLensSelection,
  params: {
    tenantSlug: string;
    displayName: string;
    homeJurisdictionCode?: string;
    defaultMarketChannelCode?: string;
    corporateLetterheadTitle?: string;
    familiesSpec?: Array<Record<string, unknown>>;
    lenses?: Array<Record<string, unknown>>;
  }
): Promise<Record<string, unknown>> {
  return apiFetchJson<Record<string, unknown>>("/api/v1/supply/closure/tenants/onboard", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      tenant_slug: params.tenantSlug,
      display_name: params.displayName,
      home_jurisdiction_code: params.homeJurisdictionCode ?? "IN",
      default_market_channel_code: params.defaultMarketChannelCode ?? "DOMESTIC_DEFAULT",
      corporate_letterhead_title: params.corporateLetterheadTitle ?? "",
      families_spec: params.familiesSpec ?? [],
      lenses: params.lenses ?? [],
    },
  });
}

// =============================================================================
// Post-SW-4 N01..N20 Supply Glassbox, Compiler DAG, Calibration & Ops Routes
// =============================================================================

export function postTriggerTriageReanalysis(
  personaLens: PersonaLensSelection,
  params?: {
    artifactIds?: string[];
    batchId?: string | null;
    includeAlreadyTriaged?: boolean;
    minConfidenceBps?: number;
    rationale?: string;
  }
): Promise<{ reanalysis_run_id: string; status: string; scanned_count?: number; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ reanalysis_run_id: string; status: string; scanned_count?: number; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/corpus-triage/reanalyze-existing",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        artifact_ids: params?.artifactIds ?? null,
        batch_id: params?.batchId ?? null,
        include_already_triaged: params?.includeAlreadyTriaged ?? true,
        min_confidence_bps: params?.minConfidenceBps ?? 0,
        rationale: params?.rationale ?? "Re-triage existing OCR pages with zero extra OCR spend.",
      },
    }
  );
}

export function fetchTriageReanalysisDiff(
  personaLens: PersonaLensSelection,
  runId: string
): Promise<TriageReanalysisDiffViewDto> {
  return apiFetchJson<TriageReanalysisDiffViewDto>(
    `/api/v1/supply/corpus-triage/reanalysis-runs/${encodeURIComponent(runId)}/diff`,
    { personaLens, requireAuth: true }
  );
}

export function postCommitTriageReanalysis(
  personaLens: PersonaLensSelection,
  runId: string,
  params: {
    acceptedCandidateIds: string[];
    rejectedCandidateIds: string[];
    stewardNote?: string;
  }
): Promise<{
  reanalysis_run_id: string;
  committed_count: number;
  rejected_count: number;
  committed_wal_lsn?: string | null;
}> {
  return apiFetchJson<{
    reanalysis_run_id: string;
    committed_count: number;
    rejected_count: number;
    committed_wal_lsn?: string | null;
  }>(`/api/v1/supply/corpus-triage/reanalysis-runs/${encodeURIComponent(runId)}/commit`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      accepted_candidate_ids: params.acceptedCandidateIds,
      rejected_candidate_ids: params.rejectedCandidateIds,
      steward_note: params.stewardNote ?? "",
    },
  });
}

export function postEnqueueFamilyGuildReanalysis(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    sliceId: string;
    variantPartitionKey?: string;
    expectedFamilyEpoch?: number | null;
    forceFullSliceReextract?: boolean;
    rationale?: string;
  }
): Promise<Record<string, unknown>> {
  return apiFetchJson<Record<string, unknown>>("/api/v1/supply/guild/reanalyze-family", {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      slice_id: params.sliceId,
      variant_partition_key: params.variantPartitionKey ?? "ROOT",
      expected_family_epoch: params.expectedFamilyEpoch ?? undefined,
      force_full_slice_reextract: params.forceFullSliceReextract ?? false,
      rationale: params.rationale ?? "Re-analyze family slices via CEGAR Guild verifier.",
    },
  });
}

export function postDryRunCrossSliceJoin(
  personaLens: PersonaLensSelection,
  params: {
    hostFamilyCode: string;
    targetFamilyCode: string;
    hostVariantPartitionKey?: string;
    targetVariantPartitionKey?: string;
    joinSlotId?: string;
    linkMode?: string;
    attachmentPolicy?: string;
    mountSlotLexorank?: string;
    physicsBoundaryKind?: string;
  }
): Promise<{ result: CrossSliceJoinDryRunResultDto; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ result: CrossSliceJoinDryRunResultDto; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/guild/joins/dry-run",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        host_family_code: params.hostFamilyCode,
        target_family_code: params.targetFamilyCode,
        host_variant_partition_key: params.hostVariantPartitionKey ?? "ROOT",
        target_variant_partition_key: params.targetVariantPartitionKey ?? "ROOT",
        join_slot_id: params.joinSlotId,
        link_mode: params.linkMode,
        attachment_policy: params.attachmentPolicy,
        mount_slot_lexorank: params.mountSlotLexorank,
        physics_boundary_kind: params.physicsBoundaryKind,
      },
    }
  );
}

export function postProposeCrossSliceJoin(
  personaLens: PersonaLensSelection,
  params: {
    hostFamilyCode: string;
    targetFamilyCode: string;
    hostAnchorId: string;
    targetAnchorId: string;
    hostPremiseBboxSha256: string;
    targetPremiseBboxSha256: string;
    hostVariantPartitionKey?: string;
    targetVariantPartitionKey?: string;
    joinSlotId?: string;
    linkMode?: string;
    attachmentPolicy?: string;
    mountSlotLexorank?: string;
    physicsBoundaryKind?: string;
    proposedBySliceId?: string;
    rationale?: string;
  }
): Promise<{ edge: Record<string, unknown>; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ edge: Record<string, unknown>; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/guild/joins/propose",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        host_family_code: params.hostFamilyCode,
        target_family_code: params.targetFamilyCode,
        host_anchor_id: params.hostAnchorId,
        target_anchor_id: params.targetAnchorId,
        host_premise_bbox_sha256: params.hostPremiseBboxSha256,
        target_premise_bbox_sha256: params.targetPremiseBboxSha256,
        host_variant_partition_key: params.hostVariantPartitionKey ?? "ROOT",
        target_variant_partition_key: params.targetVariantPartitionKey ?? "ROOT",
        join_slot_id: params.joinSlotId,
        link_mode: params.linkMode,
        attachment_policy: params.attachmentPolicy,
        mount_slot_lexorank: params.mountSlotLexorank,
        physics_boundary_kind: params.physicsBoundaryKind,
        proposed_by_slice_id: params.proposedBySliceId,
        rationale: params.rationale,
      },
    }
  );
}

export function postRevokeCrossSliceJoin(
  personaLens: PersonaLensSelection,
  joinId: string,
  params: {
    reasonCode: string;
    rationale: string;
    expectedCurrentStatus?: string;
    proposerAuthorityRole?: string;
    premiseStateSha256?: string;
  }
): Promise<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }> {
  return postCreateSupplyGovernanceProposal(personaLens, {
    proposalKind: "LANE2_RULE_OR_JOIN_ACTIVATION",
    targetRef: `join:${joinId}`,
    premiseStateSha256: params.premiseStateSha256 ?? "0".repeat(64),
    payloadJson: {
      join_id: joinId,
      reason_code: params.reasonCode,
      expected_current_status: params.expectedCurrentStatus ?? "CONFIRMED_ACTIVE",
    },
    justification: params.rationale || `Propose revocation of cross-slice join ${joinId}`,
  });
}

export function postExecuteCrossSliceJoinRevoke(
  personaLens: PersonaLensSelection,
  joinId: string,
  params: {
    expectedCurrentStatus?: string;
    reasonCode: string;
    rationale: string;
    proposerAuthorityRole?: string;
  }
): Promise<{ receipt: Record<string, unknown>; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ receipt: Record<string, unknown>; committed_wal_lsn?: string | null }>(
    `/api/v1/supply/guild/joins/${encodeURIComponent(joinId)}/revoke`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        expected_current_status: params.expectedCurrentStatus ?? "CONFIRMED_ACTIVE",
        reason_code: params.reasonCode,
        rationale: params.rationale,
        proposer_authority_role: params.proposerAuthorityRole ?? "CATALOG_STEWARD_PROPOSER",
      },
    }
  );
}

export function fetchCompilerDiagnosticProposals(
  personaLens: PersonaLensSelection,
  options?: { buildId?: string; status?: string }
): Promise<{ proposals: CompilerDiagnosticProposalDto[]; total_count: number }> {
  const qs = new URLSearchParams();
  if (options?.buildId) {
    qs.set("build_id", options.buildId);
  }
  if (options?.status) {
    qs.set("status", options.status);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<{ proposals: CompilerDiagnosticProposalDto[]; total_count: number }>(
    `/api/v1/supply/compiler/diagnostics/proposals${suffix}`,
    { personaLens, requireAuth: true }
  );
}

export function postAcceptDiagnosticProposal(
  personaLens: PersonaLensSelection,
  proposalId: string,
  params: { expectedFamilyEpoch: number; rationale?: string; humanWitnessConfirmed: boolean }
): Promise<import("../generated/supplyApiTypes").components["schemas"]["AcceptDiagnosticProposalResponse"]> {
  const body: import("../generated/supplyApiTypes").components["schemas"]["AcceptDiagnosticProposalRequest"] = {
    expected_family_epoch: params.expectedFamilyEpoch,
    rationale: params.rationale ?? "Accepted via Compiler Diagnostics Inbox.",
    human_witness_confirmed: params.humanWitnessConfirmed,
  };
  return apiFetchJson<import("../generated/supplyApiTypes").components["schemas"]["AcceptDiagnosticProposalResponse"]>(
    `/api/v1/supply/compiler/diagnostics/proposals/${encodeURIComponent(proposalId)}/accept`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: body,
    }
  );
}

export function fetchRecallBlastRadiusPreview(
  personaLens: PersonaLensSelection,
  buildId: string
): Promise<RecallBlastRadiusReportViewDto> {
  return apiFetchJson<RecallBlastRadiusReportViewDto>(
    `/api/v1/supply/compiler/epochs/${encodeURIComponent(buildId)}/recall-blast-radius`,
    { personaLens, requireAuth: true }
  );
}

export function fetchSupplyPavaCalibration(
  personaLens: PersonaLensSelection
): Promise<SupplyPavaCalibrationOverviewDto> {
  return apiFetchJson<SupplyPavaCalibrationOverviewDto>(
    "/api/v1/supply/compiler/calibration/pava",
    { personaLens, requireAuth: true }
  );
}

export function postFitSupplyPavaCalibration(
  personaLens: PersonaLensSelection,
  params?: {
    minSampleCount?: number;
    rationale?: string;
    samplePairs?: Array<Record<string, unknown>>;
  }
): Promise<{ fitted_map: Record<string, unknown>; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ fitted_map: Record<string, unknown>; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/compiler/calibration/pava/fit",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        min_sample_count: params?.minSampleCount,
        rationale: params?.rationale ?? "Recalibrate Supply confidence bands via PAVA.",
        sample_pairs: params?.samplePairs,
      },
    }
  );
}

export function postAskSupplyAdvisory(
  personaLens: PersonaLensSelection,
  params: {
    familyCode: string;
    questionText: string;
    advisoryMode?: SupplyAdvisoryMode;
    actorRole?: string;
    expectedFamilyEpoch?: number | null;
    includeCriticVerification?: boolean;
  }
): Promise<{ advisory: SupplyAdvisoryResponseDto; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ advisory: SupplyAdvisoryResponseDto; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/studio/advisory/ask",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        family_code: params.familyCode,
        question_text: params.questionText,
        advisory_mode: params.advisoryMode ?? "SCHEMA_QUERY",
        actor_role: params.actorRole,
        expected_family_epoch: params.expectedFamilyEpoch ?? undefined,
        include_critic_verification: params.includeCriticVerification ?? true,
      },
    }
  );
}

export function postTriageFeedbackNote(
  personaLens: PersonaLensSelection,
  feedbackNoteId: string,
  params: {
    familyCode: string;
    disposition: string;
    expectedFamilyEpoch?: number | null;
    linkedDiagnosticProposalId?: string | null;
    proposedSynonymPhrase?: string | null;
    targetOverlayDomain?: string | null;
    triageRationale?: string;
  }
): Promise<{
  feedback_note_id: string;
  triage_status: string;
  created_overlay_id?: string | null;
  committed_wal_lsn?: string | null;
}> {
  return apiFetchJson<{
    feedback_note_id: string;
    triage_status: string;
    created_overlay_id?: string | null;
    committed_wal_lsn?: string | null;
  }>(`/api/v1/supply/studio/feedback-notes/${encodeURIComponent(feedbackNoteId)}/triage`, {
    method: "POST",
    personaLens,
    requireAuth: true,
    bodyJson: {
      family_code: params.familyCode,
      disposition: params.disposition,
      expected_family_epoch: params.expectedFamilyEpoch ?? undefined,
      linked_diagnostic_proposal_id: params.linkedDiagnosticProposalId ?? undefined,
      proposed_synonym_phrase: params.proposedSynonymPhrase ?? undefined,
      target_overlay_domain: params.targetOverlayDomain ?? undefined,
      triage_rationale: params.triageRationale ?? "",
    },
  });
}

export async function fetchVerticalPackBindings(
  personaLens: PersonaLensSelection
): Promise<{ bindings: VerticalPackBindingDto[] }> {
  const res = await apiFetchJson<{ bindings: VerticalPackBindingDto[] }>(
    "/api/v1/supply/closure/vertical-packs/bindings",
    { personaLens, requireAuth: true }
  );
  return {
    bindings: (res.bindings ?? []).map((b) => ({
      ...b,
      pack_code: b.pack_code || b.vertical_slug || "",
      pack_version: b.pack_version || b.pack_semver || "",
      vertical_slug: b.vertical_slug ?? b.pack_code,
      pack_semver: b.pack_semver ?? b.pack_version,
    })),
  };
}

export function fetchSupplyGovernanceProposals(
  personaLens: PersonaLensSelection,
  options?: { status?: string; limit?: number }
): Promise<{ proposals: SupplyGovernanceProposalDto[] }> {
  const qs = new URLSearchParams();
  if (options?.status) qs.set("status", options.status);
  if (options?.limit !== undefined) qs.set("limit", String(options.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<{ proposals: SupplyGovernanceProposalDto[] }>(
    `/api/v1/supply/governance/proposals${suffix}`,
    { personaLens, requireAuth: true, uiActionId: "supply:list-governance-proposals" }
  );
}

export function postCreateSupplyGovernanceProposal(
  personaLens: PersonaLensSelection,
  params: {
    proposalKind: string;
    targetRef: string;
    premiseStateSha256: string;
    payloadJson: Record<string, unknown>;
    justification: string;
    ttlHours?: number;
  }
): Promise<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/governance/proposals",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      uiActionId: "supply:create-governance-proposal",
      bodyJson: {
        proposal_kind: params.proposalKind,
        target_ref: params.targetRef,
        premise_state_sha256: params.premiseStateSha256,
        payload_json: JSON.stringify(params.payloadJson),
        justification: params.justification,
        ttl_hours: params.ttlHours ?? 72,
      },
    }
  );
}

export function postCountersignSupplyGovernanceProposal(
  personaLens: PersonaLensSelection,
  proposalId: string,
  params: {
    expectedPremiseStateSha256: string;
    countersignNote?: string;
  }
): Promise<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }>(
    `/api/v1/supply/governance/proposals/${encodeURIComponent(proposalId)}/countersign`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      uiActionId: "supply:countersign-governance-proposal",
      bodyJson: {
        expected_premise_state_sha256: params.expectedPremiseStateSha256,
        countersign_note: params.countersignNote ?? "",
      },
    }
  );
}

export function postRejectSupplyGovernanceProposal(
  personaLens: PersonaLensSelection,
  proposalId: string,
  rejectReason: string
): Promise<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }>(
    `/api/v1/supply/governance/proposals/${encodeURIComponent(proposalId)}/reject`,
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      uiActionId: "supply:reject-governance-proposal",
      bodyJson: { reject_reason: rejectReason },
    }
  );
}

export function postBindVerticalPackDualKey(
  personaLens: PersonaLensSelection,
  params: {
    packCode: string;
    packVersion: string;
    rationale?: string;
    premiseStateSha256?: string;
  }
): Promise<{ proposal: SupplyGovernanceProposalDto; committed_wal_lsn?: string | null }> {
  return postCreateSupplyGovernanceProposal(personaLens, {
    proposalKind: "VERTICAL_PACK_BINDING_MUTATION",
    targetRef: `${params.packCode}@${params.packVersion}`,
    premiseStateSha256: params.premiseStateSha256 ?? "0".repeat(64),
    payloadJson: {
      pack_code: params.packCode,
      pack_version: params.packVersion,
    },
    justification: params.rationale || `Propose binding vertical pack ${params.packCode}@${params.packVersion}`,
  });
}

export function postMutateSupplyEmergencyBrake(
  personaLens: PersonaLensSelection,
  params: { engaged: boolean; reasonCode: string; rationale?: string }
): Promise<{ engaged: boolean; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ engaged: boolean; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/closure/emergency-brake",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        engaged: params.engaged,
        reason_code: params.reasonCode,
        rationale: params.rationale ?? "",
      },
    }
  );
}

export function postCalibrateSupplyFinops(
  personaLens: PersonaLensSelection,
  params: {
    billingPeriodYyyymm: string;
    costManagementBilledTotalInr?: string;
    nextVersionNumber?: number;
  }
): Promise<{ receipt: Record<string, unknown>; committed_wal_lsn?: string | null }> {
  return apiFetchJson<{ receipt: Record<string, unknown>; committed_wal_lsn?: string | null }>(
    "/api/v1/supply/closure/finops/calibrate",
    {
      method: "POST",
      personaLens,
      requireAuth: true,
      bodyJson: {
        billing_period_yyyymm: params.billingPeriodYyyymm,
        cost_management_billed_total_inr: params.costManagementBilledTotalInr,
        next_version_number: params.nextVersionNumber,
      },
    }
  );
}

export function fetchFamilyCausalProofDag(
  personaLens: PersonaLensSelection,
  familyCode: string,
  options?: { partition?: string; buildId?: string }
): Promise<{ family_code: string; variant_partition_key: string; dag: FamilyCausalProofDagDto }> {
  const qs = new URLSearchParams();
  if (options?.partition) {
    qs.set("partition", options.partition);
  }
  if (options?.buildId) {
    qs.set("build_id", options.buildId);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetchJson<{
    family_code: string;
    variant_partition_key: string;
    dag: FamilyCausalProofDagDto;
  }>(`/api/v1/supply/compiler/families/${encodeURIComponent(familyCode)}/causal-proof-dag${suffix}`, {
    personaLens,
    requireAuth: true,
  });
}




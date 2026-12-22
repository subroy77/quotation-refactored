/**
 * Pure Demand-Side Glassbox SPA Domain & Wire Type Facade (`web/src/types/demandGlassbox.ts`).
 *
 * Guardrails (`D-06 § 4.1 / § 4.5 D`, `Q-DS-58`, `P-53`, `bw03`):
 * - Strictly ZERO `api/` imports (`bw03` transitively clean across all `12` leaf panels).
 * - Strictly ZERO `any` and ZERO IEEE-754 floating-point currency fields.
 * - Exports exact `P-53` `RS485`-safe `WALL1_CURRENCY_LITERAL_RE` in 100% lockstep with
 *   `src/adapters/driving/web_api/quotation_wire_contracts.py`.
 */

import type { components } from "./generatedDemandApi";

export type SchemaComponents = components["schemas"];

export type AirlockDisposition = SchemaComponents["AirlockDisposition"];
export type AppliedFeedbackAttributionDto = SchemaComponents["AppliedFeedbackAttributionDto"];
export type ApprovalPinKind = SchemaComponents["ApprovalPinKind"];
export type ApproveOcrOverflowRequestDto = SchemaComponents["ApproveOcrOverflowRequestDto"];
export type ArtifactAirlockSummaryDto = SchemaComponents["ArtifactAirlockSummaryDto"];
export type ArtifactDispositionEntryDto = SchemaComponents["ArtifactDispositionEntryDto"];
export type AssistReasonKind = SchemaComponents["AssistReasonKind"];
export type AttributionControlState = SchemaComponents["AttributionControlState"];
export type AuthorityApprovalPinRequestDto = SchemaComponents["AuthorityApprovalPinRequestDto"];
export type AuthorityPinRecordDto = SchemaComponents["AuthorityPinRecordDto"];
export type AuthorityPinsListResponseDto = SchemaComponents["AuthorityPinsListResponseDto"];
export type AuthorityTier = SchemaComponents["AuthorityTier"];
export type BlindSpotProbeCode = SchemaComponents["BlindSpotProbeCode"];
export type BlindSpotRadarItemDto = SchemaComponents["BlindSpotRadarItemDto"];
export type BlindSpotSeverity = SchemaComponents["BlindSpotSeverity"];
export type CalibrationCohortProvenanceKind = SchemaComponents["CalibrationCohortProvenanceKind"];
export type CalibrationMapsListResponseDto = SchemaComponents["CalibrationMapsListResponseDto"];
export type CheckHashesCandidateDto = SchemaComponents["CheckHashesCandidateDto"];
export type CheckHashesItemDecisionDto = SchemaComponents["CheckHashesItemDecisionDto"];
export type CheckHashesRequestDto = SchemaComponents["CheckHashesRequestDto"];
export type CheckHashesResponseDto = SchemaComponents["CheckHashesResponseDto"];
export type ClaimCheckOverflowReceiptDto = SchemaComponents["ClaimCheckOverflowReceiptDto"];
export type CommercialScopeMode = SchemaComponents["CommercialScopeMode"];
export type CommittedTurnReceiptDto = SchemaComponents["CommittedTurnReceiptDto"];
export type CompositeVersionVectorDto = SchemaComponents["CompositeVersionVectorDto"];
export type CopilotPaceMode = SchemaComponents["CopilotPaceMode"];
export type CreateDev55OverlayRequestDto = SchemaComponents["CreateDev55OverlayRequestDto"];
export type CreateQuoteCaseRequestDto = SchemaComponents["CreateQuoteCaseRequestDto"];
export type DemandAuthModeWire = SchemaComponents["DemandAuthModeWire"];
export type DemandAutonomyKillSwitchStateDto = SchemaComponents["DemandAutonomyKillSwitchStateDto"];
export type DemandControlRoomOverviewResponseDto =
  SchemaComponents["DemandControlRoomOverviewResponseDto"];
export type DemandFinOpsEnvelopeDto = SchemaComponents["DemandFinOpsEnvelopeDto"];
export type DemandKillSwitchActionKind = SchemaComponents["DemandKillSwitchActionKind"];
export type DemandKillSwitchAuditEventDto = SchemaComponents["DemandKillSwitchAuditEventDto"];
export type DemandModelSlotBindingViewDto = SchemaComponents["DemandModelSlotBindingViewDto"];
export type DemandPreflightDisposition = SchemaComponents["DemandPreflightDisposition"];
export type DemandQosPolicyDto = SchemaComponents["DemandQosPolicyDto"];
export type DemandUatAggregateScorecardDto = SchemaComponents["DemandUatAggregateScorecardDto"];
export type DemandUatEvaluationRequestDto = SchemaComponents["DemandUatEvaluationRequestDto"];
export type DemandUatExecutionStatus = SchemaComponents["DemandUatExecutionStatus"];
export type DemandUatRunScope = SchemaComponents["DemandUatRunScope"];
export type DemandUatRunsListResponseDto = SchemaComponents["DemandUatRunsListResponseDto"];
export type Dev55OverlaysListResponseDto = SchemaComponents["Dev55OverlaysListResponseDto"];
export type Dev55SafetyExceptionOverlayDto = SchemaComponents["Dev55SafetyExceptionOverlayDto"];
export type EngineerAssistPromptCardDto = SchemaComponents["EngineerAssistPromptCardDto"];
export type EngineerTurnActionRequestDto = SchemaComponents["EngineerTurnActionRequestDto"];
export type EnqueueDemandUatRunRequestDto = SchemaComponents["EnqueueDemandUatRunRequestDto"];
export type EvidenceSourceKind = SchemaComponents["EvidenceSourceKind"];
export type ExactBpsCalibrationKnotDto = SchemaComponents["ExactBpsCalibrationKnotDto"];
export type ExactBpsIsotonicCalibrationMapDto = SchemaComponents["ExactBpsIsotonicCalibrationMapDto"];
export type ExportArtifactKind = SchemaComponents["ExportArtifactKind"];
export type FeedbackAttributionKind = SchemaComponents["FeedbackAttributionKind"];
export type FitCalibrationMapRequestDto = SchemaComponents["FitCalibrationMapRequestDto"];
export type ForkQuoteRevisionRequestDto = SchemaComponents["ForkQuoteRevisionRequestDto"];
export type FrozenQuoteIssuanceReceiptDto = SchemaComponents["FrozenQuoteIssuanceReceiptDto"];
export type GeneratedArtifactOpticalManifestDto = SchemaComponents["ArtifactOpticalManifestDto"];
export type GeneratedNormalizedBBoxBpsDto = SchemaComponents["NormalizedBBoxBpsDto"];
export type GeneratedPageExtractionCacheSummaryDto =
  SchemaComponents["PageExtractionCacheSummaryDto"];
export type GeneratedPdfSpatialAnchorDto = SchemaComponents["PdfSpatialAnchorDto"];
export type GeneratedSinglePageOpticalAnchorsDto = SchemaComponents["SinglePageOpticalAnchorsDto"];
export type GeneratedSpotlightTargetDto = SchemaComponents["SpotlightTargetDto"];
export type GeneratedSubWordAmberHaloSpanDto = SchemaComponents["SubWordAmberHaloSpanDto"];
export type GeneratedTableSpannedCellSidecarDto = SchemaComponents["TableSpannedCellSidecarDto"];
export type GeneratedTokenCalloutRefDto = SchemaComponents["TokenCalloutRefDto"];
export type GlassboxReadResponseDto = SchemaComponents["GlassboxReadResponseDto"];
export type IssueFrozenQuoteRequestDto = SchemaComponents["IssueFrozenQuoteRequestDto"];
export type JobProgressResponseDto = SchemaComponents["JobProgressResponseDto"];
export type LifecycleStage = SchemaComponents["LifecycleStage"];
export type MaskedColumnFingerprintDto = SchemaComponents["MaskedColumnFingerprintDto"];
export type MutateKillSwitchRequestDto = SchemaComponents["MutateKillSwitchRequestDto"];
export type MutateKillSwitchResponseDto = SchemaComponents["MutateKillSwitchResponseDto"];
export type NotaryKeyLifecycleState = SchemaComponents["NotaryKeyLifecycleState"];
export type NurseryRolloutStage = SchemaComponents["NurseryRolloutStage"];
export type OccConflictCode = SchemaComponents["OccConflictCode"];
export type OccTurnConflictDetailDto = SchemaComponents["OccTurnConflictDetailDto"];
export type OfflineReplayVerificationReportDto =
  SchemaComponents["OfflineReplayVerificationReportDto"];
export type OverlayCitationBadgeDto = SchemaComponents["OverlayCitationBadgeDto"];
export type OverrideArtifactMisfileRequestDto = SchemaComponents["OverrideArtifactMisfileRequestDto"];
export type OverrideArtifactMisfileResponseDto =
  SchemaComponents["OverrideArtifactMisfileResponseDto"];
export type OverridePrecedenceRank = SchemaComponents["OverridePrecedenceRank"];
export type OverridePromotionScope = SchemaComponents["OverridePromotionScope"];
export type OverrideReSolveRequestDto = SchemaComponents["OverrideReSolveRequestDto"];
export type PacketAdmissionReceiptDto = SchemaComponents["PacketAdmissionReceiptDto"];
export type PhysicsConstraintDomain = SchemaComponents["PhysicsConstraintDomain"];
export type PhysicsProofWitnessDto = SchemaComponents["PhysicsProofWitnessDto"];
export type PoCommercialSeverabilityMode = SchemaComponents["PoCommercialSeverabilityMode"];
export type PoReconciliationHyperedgeResultDto =
  SchemaComponents["PoReconciliationHyperedgeResultDto"];
export type PoReconciliationVerdictKind = SchemaComponents["PoReconciliationVerdictKind"];
export type PostCommitRevokeNoticeDto = SchemaComponents["PostCommitRevokeNoticeDto"];
export type PostOcrVerificationState = SchemaComponents["PostOcrVerificationState"];
export type ProseGateStatus = SchemaComponents["ProseGateStatus"];
export type QuoteAutonomyTier = SchemaComponents["QuoteAutonomyTier"];
export type QuoteCaseHeadDto = SchemaComponents["QuoteCaseHeadDto"];
export type QuoteCaseListResponseDto = SchemaComponents["QuoteCaseListResponseDto"];
export type QuoteOverrideReasonKind = SchemaComponents["QuoteOverrideReasonKind"];
export type RasterOverflowApprovalGrantDto = SchemaComponents["RasterOverflowApprovalGrantDto"];
export type RecallRadarItemDto = SchemaComponents["RecallRadarItemDto"];
export type RecallRadarResponseDto = SchemaComponents["RecallRadarResponseDto"];
export type ReconcilePoRequestDto = SchemaComponents["ReconcilePoRequestDto"];
export type RevisionForkReceiptDto = SchemaComponents["RevisionForkReceiptDto"];
export type SafetyExceptionAdjudicationStatus = SchemaComponents["SafetyExceptionAdjudicationStatus"];
export type SafetyExceptionClass = SchemaComponents["SafetyExceptionClass"];
export type SasCommitRequestDto = SchemaComponents["SasCommitRequestDto"];
export type SasMintRequestDto = SchemaComponents["SasMintRequestDto"];
export type SasMintResponseDto = SchemaComponents["SasMintResponseDto"];
export type SpatialEvidenceCitationDto = SchemaComponents["SpatialEvidenceCitationDto"];
export type SteeringCommandKind = SchemaComponents["SteeringCommandKind"];
export type TurnExecutionStatus = SchemaComponents["TurnExecutionStatus"];
export type TurnGlassboxEnvelopeDto = SchemaComponents["TurnGlassboxEnvelopeDto"];
export type UpdateFinOpsEnvelopeRequestDto = SchemaComponents["UpdateFinOpsEnvelopeRequestDto"];
export type UpdateQosPolicyRequestDto = SchemaComponents["UpdateQosPolicyRequestDto"];
export type UploadLaneKind = SchemaComponents["UploadLaneKind"];
export type UploadedArtifactDescriptorDto = SchemaComponents["UploadedArtifactDescriptorDto"];

// Pure UI-only Demand Glassbox contracts (`D-06 § 4.1`, `§ 4.2`, `§ 4.5`)
export type BpsCanvasSurfaceKind = "SUPPLY_CATALOG_BROCHURE" | "DEMAND_BUYER_RFQ";

export interface Signal5CanvasOverlayDto {
  readonly overlay_id: string;
  readonly unit_index: number;
  readonly modality:
    | "CAD_SHX_CALLOUT"
    | "BUYER_TEXT_REDLINE"
    | "VENDOR_FORM_FILL"
    | "BUYER_STRIKEOUT"
    | "BUYER_HIGHLIGHT_OR_STAMP"
    | "AMBIGUOUS_PUA_CHECKBOX"
    | "COLOR_DIFF_CALLOUT";
  readonly bbox_bps: {
    readonly x0_bps: number;
    readonly y0_bps: number;
    readonly x1_bps: number;
    readonly y1_bps: number;
    readonly poly8_bps: readonly [number, number, number, number, number, number, number, number] | null;
  };
  readonly label_text: string;
  readonly color_token:
    | "PURPLE_ANNOT"
    | "RED_STRIKEOUT"
    | "YELLOW_HIGHLIGHT"
    | "GREEN_DIFF"
    | "AMBER_PUA";
  readonly selection_mark_id?: string;
}

export type DualLaneUploadItemStatus =
  | "HASHING"
  | "DEDUP_SKIPPED"
  | "UPLOADING_STREAM"
  | "UPLOADING_SAS"
  | "ADMITTED"
  | "BLOCKED_SECURITY"
  | "FAILED";

export interface DualLaneUploadItem {
  readonly relativePath: string;
  readonly originalFilename: string;
  readonly byteSize: number;
  readonly sha256Hex: string;
  readonly lane: UploadLaneKind;
  readonly status: DualLaneUploadItemStatus;
  readonly disposition: DemandPreflightDisposition | null;
  readonly detailMessage: string | null;
}

export type OccRebasePhase =
  | "SYNCHRONIZED"
  | "SUBMITTING_TURN"
  | "AUTO_REBASE_READY"
  | "MANUAL_DIFF_REQUIRED";

export interface OccRebaseState {
  readonly phase: OccRebasePhase;
  readonly strongEtag: string;
  readonly vLive: CompositeVersionVectorDto;
  readonly turnSeq: number;
  readonly preemptionEpoch: number;
  readonly committedWalLsn: string;
  readonly rebaseAttempts: number;
  readonly activeConflict: OccTurnConflictDetailDto | null;
}

export const RING0_CALIBRATION_THRESHOLDS_BPS: readonly [9800, 9500, 8500] = [9800, 9500, 8500];

export const WALL1_TECHNICAL_OFFER_SCOPE_BADGE_TEXT =
  "Wall 1 — Technical Offer Only (Commercials Quoted Separately)";

// Exact P-53 lockstep with src/adapters/driving/web_api/quotation_wire_contracts.py
// Admits RS485 / RS-485 / RS232 / RS-232 / RS422 / RS-422 while blocking currency/price leaks.
export const WALL1_CURRENCY_LITERAL_RE =
  /(?:\bunit_price\b|\btotal_price\b|\bextended_amount\b|\bcurrency\b|\b(?:INR|USD|EUR|GBP|AED)\b|\bRs\.\s*[0-9]|\bRs\s+[0-9]|₹|€|£|\$\s*[0-9])/i;

export function findWall1CurrencyViolation(input: string): string | null {
  const match = WALL1_CURRENCY_LITERAL_RE.exec(input);
  return match ? match[0] : null;
}

/**
 * Pure integer micro-INR formatter (0 IEEE-754 floating-point rupee arithmetic).
 */
export function formatMicroInrExact(microInr: number): string {
  const safeInt = Number.isFinite(microInr) ? Math.trunc(microInr) : 0;
  const neg = safeInt < 0;
  const absVal = Math.abs(safeInt);
  const wholeRupees = Math.floor(absVal / 1_000_000);
  const paise = Math.floor((absVal % 1_000_000) / 10_000);
  const formattedWhole = wholeRupees.toLocaleString("en-IN");
  const sign = neg ? "-" : "";
  return `${sign}₹${formattedWhole}.${String(paise).padStart(2, "0")}`;
}

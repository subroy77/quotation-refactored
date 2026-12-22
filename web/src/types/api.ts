/**
 * Strict TypeScript API Contracts (`web/src/types/api.ts` — CA-01.5 / CA-02 / Q-S1P-15 / Q-S1P-16).
 * Zero `any`, zero IEEE-754 float money representations (all Rupee values are integer micro-INR or exact server strings).
 */

import type { components as SupplyComponents } from "../generated/supplyApiTypes";

export type SupplySchemaComponents = SupplyComponents["schemas"];

export type SystemRoleCode =
  | "QUOTATION_ENGINEER"
  | "CATALOG_STEWARD"
  | "SAFETY_APPROVER"
  | "FINOPS_ADMIN"
  | "PLATFORM_DIAGNOSTICS_DEV";

export type PersonaLensSelection = "ALL" | SystemRoleCode;

export type WorkbenchScreenId =
  | "screen-1-enquiries"
  | "screen-2-review"
  | "screen-3-uat"
  | "screen-4-ops-finops"
  | "screen-5a-intake-triage"
  | "screen-5b-compiler-epochs"
  | "screen-5c-reference-desk";

export interface HealthzPayload {
  status: string;
  app_env: string;
  git_sha: string;
  postgres_pgbouncer_6432: string;
  blob_storage: string;
  uid: number;
}

export type WorkbenchAuthModeCode =
  | "ENTRA_OIDC_V2"
  | "EPHEMERAL_OIDC_RS256";

export interface AuthBootstrapConfig {
  auth_mode: WorkbenchAuthModeCode;
  entra_tenant_id: string;
  entra_client_id: string;
  authority_url: string;
  day1_tenant_uuid: string | null;
  available_roles: SystemRoleCode[];
  active_cartridge_epoch_id: string | null;
  active_cartridge_merkle_root: string;
  tenant_display_name?: string;
  /** Test personas offered for local sign-in; empty unless the gateway runs `EPHEMERAL_OIDC_RS256` locally. */
  stage1_personas?: LocalDevPersonaOption[];
}

export interface LocalDevPersonaOption {
  persona_key: string;
  display_name: string;
  entra_oid: string;
  roles: string[];
  organizational_title: string;
}

export interface PrincipalProfilePayload {
  tenant_id: string;
  entra_tid: string;
  entra_oid: string;
  display_name: string;
  upn_snapshot: string;
  granted_roles: SystemRoleCode[];
  effective_roles: SystemRoleCode[];
  is_persona_filtered: boolean;
  effective_permissions: string[];
  can_inspect_workflow_traces?: boolean;
  auth_mode: string;
  token_uti: string;
  auth_age_seconds?: number;
  tenant_display_name?: string;
  active_cartridge_epoch_id?: string | null;
  active_cartridge_merkle_root?: string | null;
}

export interface MigrationReceiptItem {
  version_num: number;
  filename: string;
  sql_sha256: string;
  applied_at_utc: string;
  execution_ms: number;
  disk_sha256_matches: boolean;
}

export interface AdminMigrationsPayload {
  tenant_id: string;
  viewer_oid: string;
  viewer_effective_roles: SystemRoleCode[];
  can_govern_finops: boolean;
  postgres_pgbouncer_6432: string;
  all_checksums_verified: boolean;
  migration_count: number;
  migrations: MigrationReceiptItem[];
}

export interface FinOpsSummaryRollupDto {
  tenant_id: string;
  monthly_wall_cap_micro_inr: number;
  cold_start_seed_cap_micro_inr: number;
  supply_monthly_delta_cap_micro_inr: number;
  safety_reserve_cap_micro_inr: number;
  total_billed_micro_inr: number;
  total_avoided_micro_inr: number;
  cold_start_seed_billed_micro_inr: number;
  supply_monthly_delta_billed_micro_inr: number;
  demand_live_quote_billed_micro_inr: number;
  billed_call_count: number;
  cache_hit_avoided_count: number;
  total_ocr_pages: number;
  total_tokens: number;
  formatted_total_billed_inr: string;
  formatted_monthly_wall_cap_inr: string;
  formatted_cold_start_billed_inr: string;
  formatted_cold_start_cap_inr: string;
  formatted_supply_delta_billed_inr: string;
  formatted_supply_delta_cap_inr: string;
  formatted_demand_billed_inr: string;
  formatted_cache_avoided_inr: string;
}

export interface FinOpsUsageEventDto {
  usage_event_id: string;
  recorded_at_utc: string;
  economic_plane: string;
  lifecycle_cohort: string;
  operation_stage: string;
  cache_disposition: string;
  w3c_trace_id: string;
  rate_card_id: string;
  ocr_pages_count: number;
  billed_cost_micro_inr: number;
  avoided_cost_micro_inr: number;
}

export interface FinOpsSummaryPayload {
  storage_mode: string;
  summary: FinOpsSummaryRollupDto;
  recent_events: FinOpsUsageEventDto[];
}

export interface WormGovernancePinDto {
  seq_id: number;
  event_id: string;
  tenant_id: string;
  event_type: string;
  file_sha256: string;
  claim_check_uri: string | null;
  entra_tid: string;
  entra_oid: string;
  actor_display_snapshot: string;
  roles_exercised: string[];
  token_uti: string;
  auth_mode: string;
  reason_code: string;
  payload_jcs_sha256: string;
  notary_key_id: string;
  notary_ed25519_sig_hex: string;
  prev_chain_sha256: string;
  row_chain_sha256: string;
  recorded_at_utc: string;
  signature_verified: boolean;
  decision_payload?: Record<string, unknown> | null;
  artifact_id?: string | null;
  epoch_id?: string | null;
}

export interface GovernanceWormPinsPayload {
  tenant_id: string;
  active_notary_key_id: string;
  active_notary_public_key_hex: string;
  chain_valid: boolean;
  checked_row_count: number;
  head_chain_sha256: string;
  failure_reason: string | null;
  total_count?: number;
  filtered_count?: number;
  offset?: number;
  limit?: number;
  has_more?: boolean;
  pins: WormGovernancePinDto[];
}

export interface SignTestGovernancePinResponse {
  pin: WormGovernancePinDto;
  claim_check_receipt: {
    container_name: string;
    blob_name: string;
    claim_check_uri: string;
    sha256_hex: string;
    byte_length: number;
    version_id: string | null;
  };
  w3c_traceparent: string;
}

export interface LegacySummaryPayload {
  cartridge_epoch_id?: string;
  merkle_root_sha256?: string;
  catalog_family_count?: number;
  catalog_pdf_count?: number;
  linker_all_passed?: boolean;
}

export type BatchExecutionModeCode = "INSTANT_DRAIN" | "KEDA_ACA_JOB";

export type AdaptivePollerGearCode =
  | "GEAR_1_ACTIVE_1500MS"
  | "GEAR_2_HIDDEN_10000MS"
  | "GEAR_3_QUIESCENT_HALTED_0RPS"
  | "GEAR_4_FAULT_BACKOFF";

export interface FencedJobItemDto {
  job_id: string;
  batch_id: string;
  tenant_id: string;
  item_index: number;
  item_label: string;
  source_kind: string;
  file_sha256: string;
  claim_check_uri: string | null;
  status: string;
  priority: number;
  lease_owner: string | null;
  lease_token: number;
  lease_expires_at_utc: string | null;
  attempt_count: number;
  max_attempts: number;
  completed_units: number;
  total_units: number;
  progress_seq: number;
  w3c_traceparent: string;
  simulated_behavior: string;
  last_error_code: string | null;
  updated_at_utc: string;
}

export interface BatchProgressCountsDto {
  total: number;
  in_flight: number;
  queued: number;
  leased_running: number;
  succeeded: number;
  awaiting_triage: number;
  dead_letter_errors: number;
}

export interface BatchProgressSnapshotDto {
  batch_id: string;
  tenant_id: string;
  batch_label: string;
  execution_mode: BatchExecutionModeCode | string;
  created_by_display: string;
  created_at_utc: string;
  cursor_seq: number;
  weak_etag: string;
  quiescent: boolean;
  not_modified_304: boolean;
  counts: BatchProgressCountsDto;
  changed_jobs: FencedJobItemDto[];
}

export interface StartTestBatchResponseDto {
  batch_id: string;
  storage_mode: string;
  snapshot: BatchProgressSnapshotDto;
  enqueued_jobs_count: number;
  already_in_flight_attached?: boolean;
}

export interface LatestBatchPayloadDto {
  latest_batch_id: string | null;
  snapshot: BatchProgressSnapshotDto | null;
}

export type SupplyArtifactClassCode =
  | "CATALOG_OR_IOM_PDF"
  | "QA_STATUTORY_CERT_PDF"
  | "CORPORATE_OUTPUT_TEMPLATE"
  | "NORMATIVE_STANDARD_SEED";

export type PreFlightDispositionCode =
  | "SKIP_ALREADY_COMMITTED"
  | "REPROCESS_SERVER_CACHED_NO_UPLOAD"
  | "ATTACH_IN_FLIGHT_JOB"
  | "BLOCKED_PREVIOUSLY_SECURITY_REJECTED"
  | "UPLOAD_REQUIRED";

export type UploadLaneCode =
  | "NONE"
  | "H1A_GATEWAY_MULTIPART"
  | "H1B_PRESIGNED_BLOB_SAS";

export interface PreFlightDecisionDto {
  item_index: number;
  relative_path: string;
  original_filename: string;
  byte_size: number;
  client_sha256: string;
  artifact_class: SupplyArtifactClassCode;
  pipeline_target: string;
  disposition: PreFlightDispositionCode;
  recommended_lane: UploadLaneCode;
  job_id: string | null;
  existing_artifact_id: string | null;
  intra_batch_duplicate_of_index: number | null;
}

export interface PreFlightBatchPlanDto {
  batch_id: string;
  tenant_id: string;
  door_kind: string;
  batch_release_policy: string;
  reextract_mode: string;
  total_candidates: number;
  upload_required_count: number;
  dedup_skipped_count: number;
  reprocess_cached_count: number;
  attached_in_flight_count: number;
  blocked_security_count: number;
  intra_batch_dedup_count: number;
  decisions: PreFlightDecisionDto[];
}

export interface SupplyBatchProgressCountsDto {
  total: number;
  in_flight: number;
  awaiting_upload: number;
  received_claim_check: number;
  arrived_verified_w2: number;
  awaiting_triage?: number;
  green_staged?: number;
  excluded_by_steward?: number;
  dedup_skipped: number;
  quarantined_or_rejected: number;
  committed_regime_1: number;
}

export interface SupplyIngestionJobSummaryDto {
  job_id: string;
  batch_id: string;
  tenant_id: string;
  artifact_id: string | null;
  item_index: number;
  original_filename: string;
  relative_path: string;
  artifact_class: SupplyArtifactClassCode;
  door_kind: string;
  upload_lane: UploadLaneCode;
  declared_byte_size: number;
  client_claimed_sha256: string;
  verified_file_sha256: string | null;
  hash_verified_by_server: boolean;
  quarantine_blob_uri: string | null;
  status: string;
  lease_token: number;
  attempt_count: number;
  max_attempts: number;
  completed_units: number;
  total_units: number;
  progress_seq: number;
  w3c_traceparent: string;
  error_code: string | null;
  updated_at_utc: string;
}

export interface SupplyBatchProgressSnapshotDto {
  batch_id: string;
  tenant_id: string;
  batch_label: string;
  door_kind: string;
  batch_release_policy: string;
  created_by_display: string;
  created_at_utc: string;
  cursor_seq: number;
  weak_etag: string;
  quiescent: boolean;
  not_modified_304: boolean;
  ratified_manifest_pin_id?: string | null;
  counts: SupplyBatchProgressCountsDto;
  changed_jobs: SupplyIngestionJobSummaryDto[];
}

export interface CheckHashesResponseDto {
  plan: PreFlightBatchPlanDto;
  ignored_os_noise_count: number;
  snapshot: SupplyBatchProgressSnapshotDto | null;
}

export interface SupplySourceArtifactDto {
  artifact_id: string;
  tenant_id: string;
  file_sha256: string;
  original_filename: string;
  relative_path: string;
  declared_mime_type: string;
  byte_size: number;
  artifact_class: SupplyArtifactClassCode;
  pipeline_target: string;
  door_kind: string;
  quarantine_blob_uri: string | null;
  sanitized_blob_uri: string | null;
  page_or_unit_count: number | null;
  active_extraction_gen: number;
  active_extractor_version: string;
  artifact_status: string;
  requires_safety_countersign: boolean;
  uploaded_by_oid: string;
  uploaded_by_display: string;
  worm_sealed_at_utc: string | null;
  created_at_utc: string;
  updated_at_utc: string;
}

export interface SupplyArtifactsInventoryPayload {
  tenant_id: string;
  artifact_count: number;
  total_count?: number;
  filtered_count?: number;
  studio_ready_count?: number;
  pending_ocr_count?: number;
  certs_standards_count?: number;
  total_bytes: number;
  offset?: number;
  limit?: number;
  has_more?: boolean;
  folders?: Array<{ folder: string; count: number }>;
  artifacts: SupplySourceArtifactDto[];
}

export interface SasInitResponseDto {
  upload_id: string;
  batch_id: string;
  sas_upload_url: string;
  staging_blob_path: string;
  expires_at_utc: string;
  block_chunk_bytes: number;
  permissions: string;
}

export interface SasCommitResponseDto {
  upload_id: string;
  verified_head_byte_size: number;
  enqueued_job: SupplyIngestionJobSummaryDto;
  snapshot: SupplyBatchProgressSnapshotDto | null;
}

export type PdfAnchorKindCode =
  | "PDF_ORDERING_BOX"
  | "PDF_SPEC_TABLE"
  | "PDF_FIGURE_CALLOUT"
  | "PDF_PROSE_BLOCK";

export interface NormalizedBBoxBpsDto {
  x0_bps: number;
  y0_bps: number;
  x1_bps: number;
  y1_bps: number;
  poly8_bps: [number, number, number, number, number, number, number, number] | null;
}

export interface SubWordAmberHaloSpanDto {
  token_text: string;
  native_witness_token: string | null;
  reason_code: string;
  bbox_bps: NormalizedBBoxBpsDto;
  word_conf_bps: number;
}

export interface TokenCalloutRefDto {
  host_span: string;
  clean_token: string;
  marker: string;
  position: "INLINE" | "TRAILING" | "LEADING";
  bbox_bps: NormalizedBBoxBpsDto | null;
}

export interface TableSpannedCellSidecarDto {
  row_idx: number;
  col_idx: number;
  row_span?: number;
  col_span?: number;
  content: string;
  clean_content?: string;
  is_header?: boolean;
  spanned_from: [number, number] | null;
  bbox_bps: NormalizedBBoxBpsDto;
}

export interface PdfSpatialAnchorDto {
  anchor_id: string;
  block_lexorank: string;
  anchor_kind: PdfAnchorKindCode;
  bbox_bps: NormalizedBBoxBpsDto;
  optical_conf_bps: number;
  content_angle_cdeg: number;
  span_angle_cdeg: number;
  markdown_preview: string;
  glyph_premise_sha256: string;
  row_count: number;
  col_count: number;
  has_merged_spans: boolean;
  primary_archetype: string | null;
  table_facets: string[];
  table_label: string | null;
  continuation_candidate: boolean;
  is_engineering_footnote: boolean;
  is_shared_legend: boolean;
  is_visual_figure?: boolean;
  heading_level?: number;
  footnote_markers: string[];
  unresolved_callout_markers: string[];
  cross_ref_hints: string[];
  watermark_flags: string[];
  dual_witness_conflicts: string[];
  amber_halo_spans?: SubWordAmberHaloSpanDto[];
  callout_refs?: TokenCalloutRefDto[];
  html_table_preview?: string | null;
  cells?: TableSpannedCellSidecarDto[];
}

export interface PageExtractionCacheSummaryDto {
  unit_index: number;
  unit_sha256: string;
  engine_fingerprint: string;
  normalizer_version: number;
  normalizer_algo_rev?: number;
  extractor_version: string;
  png_blob_uri: string;
  raw_engine_blob_uri: string;
  anchors_blob_uri: string;
  width_px: number;
  height_px: number;
  effective_dpi: number;
  content_angle_cdeg: number;
  text_layer_corrupt: boolean;
  gibberish_ratio_bps: number;
  triggered_signals: string[];
  optical_conf_bps: number;
  anchor_count: number;
  word_coverage_bps?: number;
  cache_disposition: string;
  status_watermarks: string[];
}

export interface SpotlightTargetDto {
  unit_index: number;
  anchor_id: string;
  sub_span_ref: string;
  bbox_bps: NormalizedBBoxBpsDto;
}

export interface ArtifactOpticalManifestDto {
  tenant_id: string;
  artifact_id: string;
  original_filename: string;
  file_sha256: string;
  artifact_status: string;
  extraction_gen: number;
  active_extractor_version: string;
  page_count: number;
  billed_pages_count: number;
  cache_avoided_pages_count: number;
  billed_micro_inr: number;
  avoided_micro_inr: number;
  formatted_billed_inr: string;
  formatted_avoided_inr: string;
  pages: PageExtractionCacheSummaryDto[];
  anchors_by_page: Record<string, PdfSpatialAnchorDto[]>;
  hydrated_sidecar_pages?: number[];
  spotlight_target: SpotlightTargetDto | null;
}

export interface OpticalExtractionDrainReportDto {
  worker_id: string;
  extractor_fingerprint: string;
  claimed_jobs_count: number;
  completed_jobs_count: number;
  halted_jobs_count: number;
  budget_paused_jobs_count: number;
  stale_fenced_abort_count: number;
  billed_pages_count: number;
  cache_hit_pages_count: number;
  renormalized_pages_count: number;
  billed_micro_inr: number;
  avoided_micro_inr: number;
  preempted_early: boolean;
}

export interface SinglePageOpticalAnchorsDto {
  tenant_id: string;
  artifact_id: string;
  extraction_gen: number;
  unit_index: number;
  page: PageExtractionCacheSummaryDto;
  anchors: PdfSpatialAnchorDto[];
  hydrated_sidecar: boolean;
  spotlight_target: SpotlightTargetDto | null;
}

export interface TriggerOpticalExtractionResponseDto {
  tenant_id: string;
  batch_id: string | null;
  affected_batch_ids?: string[];
  artifact_id: string | null;
  execution_mode: string;
  reextract_mode: string;
  enqueued_w4_jobs_count?: number;
  enqueued_optical_jobs_count?: number;
  optical_extraction_report?: OpticalExtractionDrainReportDto | null;
  manifest: ArtifactOpticalManifestDto | null;
  committed_wal_lsn?: string;
}

export interface CachedPagePngResult {
  blob: Blob;
  etag: string;
  httpStatus: 200 | 304;
  verifiedBytes: number;
  serverLatencyMs: number;
  clientRoundtripMs: number;
}

export type SliceAuthorityRoleCode =
  | "C1_GENERATIVE_MASTER"
  | "C1_SUMMARY_COMPANION"
  | "C2_EXTENSION_SUPPLEMENT"
  | "C3_PARTNER_OEM_MASTER"
  | "C4_MARKET_COMPENDIUM"
  | "S1_2_IOM_MANUAL"
  | "S1_6_STATUTORY_CERT";

export type SliceTopologyCode =
  | "FULL_ARTIFACT"
  | "CONTIGUOUS_RANGE"
  | "SPARSE_PAGE_SET"
  | "CO_PRINTED_SHARED_PAGES";

export type OverlapResolutionModeCode =
  | "MODE_1_PRIMARY_AND_SUMMARY"
  | "MODE_2_VARIANT_PARTITION"
  | "MODE_3_SUPERSEDE_PRIOR"
  | "MODE_4_SEPARATE_COUSIN_FAMILY"
  | "SINGLE_ARTIFACT_SLICE_PIN";

export interface GenerativeSlotDensityScoreDto {
  has_ordering_box: boolean;
  slot_count: number;
  total_option_token_chars: number;
  cad_formula_count: number;
  spec_table_count: number;
  score_points: number;
}

export interface SixDomainAuthorityVectorDto {
  t_grammar: string;
  t_physics: string;
  t_statutory: string;
  t_accessories: string;
  t_marketing: string;
  t_enclosure: string;
}

export interface ProposedArtifactSliceDto {
  target_family_code: string;
  variant_partition_key: string;
  slice_role: SliceAuthorityRoleCode;
  slice_topology: SliceTopologyCode;
  unit_indices: number[];
  unit_start: number;
  unit_end: number;
  family_selector_hint: string | null;
  market_scope_tags: string[];
  authority_vector: SixDomainAuthorityVectorDto;
  density_score: GenerativeSlotDensityScoreDto;
  cited_block_lexoranks: string[];
  supersedes_artifact_id: string | null;
  rationale_summary: string;
  suggested_variant_partition_key: string | null;
  cousin_taxonomy_edge_hint: Record<string, string> | null;
}

export interface TierAHintDeltaDto {
  tier_a_evidence_band: string;
  tier_a_confidence_bps: number;
  tier_a_family_codes: string[];
  tier_a_slice_roles: string[];
  tier_a_is_multi_family_split: boolean;
  tier_a_has_typo_correction: boolean;
  delta_summary: string;
}

export interface TriageExplainabilityProvenanceDto {
  triage_tier: string;
  adapter_name: string;
  model_deployment_name?: string | null;
  triage_rationale_summary: string;
  tier_a_hint_delta?: TierAHintDeltaDto | null;
  w3c_trace_id?: string | null;
  slice_rationales?: string[];
}

export interface StewardTriageAskReproposeResponseDto {
  advisory_event_id: string;
  job_id: string;
  artifact_id: string;
  triage_tier: string;
  model_slot_used: string;
  model_deployment_name?: string | null;
  answer_summary: string;
  triage_rationale_summary: string;
  evidence_band: string;
  is_multi_family_compendium_split: boolean;
  has_lexical_typo_correction: boolean;
  has_authority_conflict_with_existing: boolean;
  proposed_slices: ProposedArtifactSliceDto[];
  zero_auto_write_attested: boolean;
  w3c_trace_id: string;
  prompt_tokens: number;
  completion_tokens: number;
  committed_wal_lsn: string;
}

export interface SourceTriageProposalDto {
  artifact_id: string;
  original_filename: string;
  total_units: number;
  evidence_band: string;
  triage_confidence_bps: number;
  outcome_status: string;
  proposed_slices: ProposedArtifactSliceDto[];
  has_lexical_typo_correction: boolean;
  is_multi_family_compendium_split: boolean;
  has_authority_conflict_with_existing: boolean;
  adapter_name: string;
  wire_schema_sha256: string | null;
  clamp_reasons: string[];
  invariant_violations: string[];
  basis_family_epochs: Record<string, number>;
  min_optical_conf_bps: number;
  primary_density_points: number;
  page1_heading?: string | null;
  triage_tier?: string;
  model_deployment_name?: string | null;
  triage_rationale_summary?: string;
  tier_a_hint_delta?: TierAHintDeltaDto | null;
  w3c_trace_id?: string | null;
}

export interface CommittedSourceSliceDto {
  slice_id: string;
  tenant_id: string;
  artifact_id: string;
  extraction_gen: number;
  target_family_code: string;
  variant_partition_key: string;
  slice_role: SliceAuthorityRoleCode;
  slice_topology: SliceTopologyCode;
  unit_indices: number[];
  unit_start: number;
  unit_end: number;
  family_selector_hint: string | null;
  market_scope_tags: string[];
  slice_status: string;
  authority_matrix_json: Record<string, unknown>;
  triage_confidence_bps: number;
  created_at_utc: string;
  rationale_summary?: string;
}

export interface TriageQueueItemCardDto {
  job_id: string;
  batch_id: string;
  artifact_id: string;
  extraction_gen: number;
  original_filename: string;
  relative_path: string;
  total_units: number;
  job_status: string;
  error_code: string | null;
  proposal: SourceTriageProposalDto | null;
  committed_slices: CommittedSourceSliceDto[];
  resolved_triage_pin_id: string | null;
  sibling_c2_sources?: string[];
  page1_heading?: string | null;
  triage_provenance?: TriageExplainabilityProvenanceDto | null;
  w3c_trace_id?: string | null;
}

export interface ExistingActiveSliceSummaryDto {
  slice_id: string;
  artifact_id: string;
  original_filename: string;
  target_family_code: string;
  variant_partition_key: string;
  slice_role: SliceAuthorityRoleCode;
  slice_topology: SliceTopologyCode;
  unit_indices: number[];
  density_points: number;
}

export interface TriageClusterConflictGroupViewDto {
  cluster_key: string;
  target_family_code: string;
  variant_partition_key: string;
  recommended_mode: OverlapResolutionModeCode;
  recommendation_reason: string;
  current_family_epochs: Record<string, number>;
  candidates: TriageQueueItemCardDto[];
  existing_active_slices: ExistingActiveSliceSummaryDto[];
}

export interface ReadyTriageFamilyFacetDto {
  family_code: string;
  count: number;
}

export interface ReadyTriagePageSnapshotDto {
  tenant_id: string;
  batch_id: string | null;
  group_by: string;
  total_count: number;
  staged_count: number;
  sealed_count: number;
  filtered_count: number;
  offset: number;
  limit: number;
  has_more: boolean;
  items: TriageQueueItemCardDto[];
  family_facets: ReadyTriageFamilyFacetDto[];
}

export interface BatchTriageQueueSnapshotDto {
  tenant_id: string;
  batch_id: string | null;
  counts: {
    amber_overlap_cluster_count: number;
    amber_single_card_count: number;
    amber_total_items: number;
    green_staged_count: number;
    pending_w5_count: number;
    outbox_rows_emitted_count: number;
  };
  green_items_included?: boolean;
  current_family_epochs: Record<string, number>;
  amber_overlap_clusters: TriageClusterConflictGroupViewDto[];
  amber_single_cards: TriageQueueItemCardDto[];
  green_staged_items: TriageQueueItemCardDto[];
}

export interface CorpusTriageRunResponseDto {
  execution_mode?: string;
  enqueued_count?: number;
  escalated_to_keda?: boolean;
  batch_id?: string | null;
  affected_batch_ids?: string[];
  remaining_pending_w5_count?: number;
  has_more_pending?: boolean;
  committed_wal_lsn?: string;
  report: CorpusTriageRunReportDto;
  queue: BatchTriageQueueSnapshotDto;
}

export interface CorpusTriageRunReportDto {
  tenant_id: string;
  batch_id: string | null;
  adapter_name: string;
  evaluated_count: number;
  green_auto_staged_count: number;
  amber_parked_count: number;
  overlap_cluster_count: number;
  epoch_race_demoted_count: number;
  quarantined_count: number;
  stp_committed_count?: number;
  outbox_rows_emitted_count: number;
}

export interface StewardTriagePinDto {
  triage_pin_id: string;
  tenant_id: string;
  job_id: string;
  artifact_id: string;
  steward_oid: string;
  steward_display: string;
  roles_exercised: string[];
  resolution_kind: string;
  pin_jcs_sha256: string;
  notary_key_id: string;
  ed25519_sig_hex: string;
  pinned_at_utc: string;
}

export interface ResolveStewardTriageResponseDto {
  status: string;
  triage_pins: StewardTriagePinDto[];
  committed_slices: CommittedSourceSliceDto[];
  superseded_slice_ids: string[];
  updated_family_epochs: Record<string, number>;
  transitioned_job_ids: string[];
  outbox_rows_emitted_count: number;
}

export interface BlockingCohortJobCardDto {
  job_id: string;
  batch_id: string;
  original_filename: string;
  status: string;
  error_code: string | null;
  explicitly_excluded_by_steward: boolean;
  updated_at_utc: string;
}

export interface BatchManifestPinDto {
  manifest_pin_id: string;
  tenant_id: string;
  batch_id: string;
  cohort_seal_id: string | null;
  steward_oid: string;
  steward_display: string;
  committed_job_count: number;
  excluded_job_count: number;
  manifest_jcs_sha256: string;
  notary_key_id: string;
  ed25519_sig_hex: string;
  ratified_at_utc: string;
}

export interface CohortBarrierStatusSnapshotDto {
  tenant_id: string;
  batch_id: string | null;
  cohort_etag: string;
  has_active_sealed_epoch: boolean;
  batch_release_policy: string;
  unratified_batch_ids: string[];
  counts: {
    in_flight_count: number;
    awaiting_triage_count: number;
    unexcluded_error_count: number;
    excluded_error_count: number;
    staged_ready_count: number;
    committed_regime_1_count: number;
    pending_outbox_count: number;
    total_outbox_count: number;
  };
  ready_to_ratify: boolean;
  blocker_summary: string | null;
  blocking_error_jobs: BlockingCohortJobCardDto[];
  recent_manifest_pins: BatchManifestPinDto[];
}

export interface CohortRatificationOutcomeDto {
  cohort_seal_id: string;
  tenant_id: string;
  ratified_batch_ids: string[];
  manifest_pins: BatchManifestPinDto[];
  committed_jobs_count: number;
  excluded_jobs_count: number;
  emitted_outbox_rows_count: number;
  uploaded_manifests_count: number;
  idempotent_replay: boolean;
}

export interface JobExclusionOutcomeDto {
  job_id: string;
  batch_id: string;
  status: string;
  explicitly_excluded_by_steward: boolean;
  worm_event_id: string;
  reason_code: string;
}

export interface OutboxRowPreviewDto {
  outbox_seq: number;
  event_id: string;
  event_type: string;
  event_idempotency_key: string;
  target_family_code: string;
  family_epoch: number;
  slice_id: string | null;
  status: string;
  delta_kind: string;
  dirty_units_count: number;
  removed_hashes_count: number;
  reordered_only: boolean;
  slice_manifest_blob_uri: string | null;
  payload_bytes: number;
  created_at_utc: string;
}

export interface OutboxSummarySnapshotDto {
  tenant_id: string;
  total_count: number;
  filtered_count?: number;
  pending_count: number;
  processed_count: number;
  offset?: number;
  limit?: number;
  has_more?: boolean;
  counts_by_event_type: Record<string, number>;
  recent_rows: OutboxRowPreviewDto[];
}

export type ExternalConnectorKindCode =
  | "AZURE_BLOB_DROP_ZONE_PREFIX"
  | "SHAREPOINT_GRAPH_SITE_DRIVE";

export interface ExternalConnectorDto {
  connector_id: string;
  tenant_id: string;
  connector_kind: ExternalConnectorKindCode;
  connector_display_name: string;
  remote_scope_locator: string;
  default_artifact_class: string;
  delta_cursor_token: string | null;
  is_enabled: boolean;
  last_polled_at_utc: string | null;
  created_at_utc: string;
  updated_at_utc: string;
}

export interface DiscoveredExternalCandidateDto {
  candidate_id: string;
  tenant_id: string;
  connector_id: string;
  connector_kind: ExternalConnectorKindCode;
  connector_display_name: string;
  remote_item_id: string;
  remote_version_fingerprint: string;
  relative_folder_path: string;
  original_filename: string;
  declared_byte_size: number;
  remote_last_modified_utc: string;
  artifact_class: string;
  stability_state:
    | "COOLING_DOWN_ACTIVE_EDIT"
    | "FLAGGED_DRAFT_UNCHECKED"
    | "READY_FOR_STEWARD_ADMIT"
    | "ADMITTED_TO_STAGE_W1"
    | "DISMISSED_BY_STEWARD";
  seconds_until_ready: number;
  admitted_by_entra_oid: string | null;
  admitted_job_id: string | null;
  dismissed_by_entra_oid: string | null;
  dismiss_reason: string | null;
  discovered_at_utc: string;
  updated_at_utc: string;
}

export interface DiscoveryTraySummaryDto {
  total_count: number;
  ready_count: number;
  flagged_draft_count: number;
  cooling_down_count: number;
  admitted_count: number;
  dismissed_count: number;
}

export interface DiscoveryTrayResponseDto {
  tenant_id: string;
  default_drop_zone_locator: string;
  connectors: ExternalConnectorDto[];
  candidates: DiscoveredExternalCandidateDto[];
  summary: DiscoveryTraySummaryDto;
  filtered_count?: number;
  limit?: number;
  offset?: number;
  has_more?: boolean;
}

export interface DiscoveryPollRunReportDto {
  tenant_id: string;
  connectors_polled_count: number;
  observed_count: number;
  ignored_os_noise_count: number;
  cooling_down_count: number;
  flagged_draft_count: number;
  ready_count: number;
  dedup_existing_count: number;
  errors: string[];
}

export interface DiscoveryAdmitOutcomeDto {
  batch_id: string;
  batch_ids?: string[];
  batch_release_policy: string;
  admitted_count: number;
  admitted_job_ids: string[];
  admitted_artifact_ids: string[];
  admitted_candidate_ids: string[];
}

export type TemplateArtifactSlotCode =
  | "TECH_OFFER_LETTERHEAD_DOCX"
  | "ISA20_DATASHEET_PAGED_HTML"
  | "STANDARD_QAP_ANNEXURE_DOCX"
  | "MASTER_SCHEDULE_AND_TQ_XLSX"
  | "PHASE2_COMMERCIAL_BOQ_DOCX";

export type TemplateResolutionTierCode =
  | "TIER_1_STEWARD_UPLOADED_WORM_ASSET"
  | "TIER_2_BUILT_IN_CANONICAL_PACK";

export type MarketProfileScopeCode =
  | "ALL_MARKETS"
  | "DOMESTIC_INDIA"
  | "EXPORT_INTERNATIONAL";

export interface CoalescedPlaceholderDto {
  raw_token: string;
  canonical_anchors: string[];
  location_part: string;
  was_split_across_runs: boolean;
  is_hidden_violation: boolean;
  hidden_reason: string | null;
}

export interface CorporateTemplateAssetDto {
  template_asset_id: string;
  template_slot_role: TemplateArtifactSlotCode;
  tier_kind: TemplateResolutionTierCode;
  original_filename: string;
  media_type: string;
  asset_sha256: string;
  size_bytes: number;
  worm_blob_uri: string;
  worm_blob_version_id: string | null;
  detected_anchor_slots: string[];
  canonical_safety_anchors: string[];
  coalesced_placeholders: CoalescedPlaceholderDto[];
  market_profile_scope: MarketProfileScopeCode;
  uploaded_by_display: string;
  created_at_utc: string;
  worm_governance_event_id: string | null;
}

export interface CheckC8SlotAuditItemDto {
  anchor_key: string;
  display_label: string;
  description: string;
  present_in_docx: boolean;
  present_in_html: boolean;
  hidden_violation: boolean;
  status: "PASS" | "MISSING" | "HIDDEN_VIOLATION";
}

export interface CheckC8VerificationReportDto {
  passed: boolean;
  verified_anchor_count: number;
  required_anchor_count: number;
  pricing_in_scope: boolean;
  items: CheckC8SlotAuditItemDto[];
  diagnostics: string[];
}

export interface CorporateTemplatePackManifestDto {
  schema_version: string;
  tenant_id: string;
  market_profile_scope: MarketProfileScopeCode;
  pack_sha256: string;
  active_slots: Record<string, CorporateTemplateAssetDto>;
}

export interface TemplatePackBindingDto {
  pack_binding_id: string;
  tenant_id: string;
  build_id: string | null;
  cartridge_epoch_sha: string | null;
  market_profile_scope: MarketProfileScopeCode;
  is_active_draft: boolean;
  pack_sha256: string;
  check_c8_verified_at_utc: string;
  bound_by_display: string;
  worm_governance_event_id: string | null;
  manifest: CorporateTemplatePackManifestDto;
  check_c8_report: CheckC8VerificationReportDto;
}

export interface ParkedTemplateSlotDto {
  template_slot_role: TemplateArtifactSlotCode;
  display_name: string;
  status: string;
  reason: string;
}

export interface StationeryStudioOverviewDto {
  active_pack: TemplatePackBindingDto;
  uploaded_assets: CorporateTemplateAssetDto[];
  parked_slots: ParkedTemplateSlotDto[];
  weasyprint_probe: {
    native_available: boolean;
    detail: string;
  };
  limits: {
    max_archive_bytes: number;
    max_html_bytes: number;
  };
  can_manage_templates: boolean;
}

export interface TemplateUploadRejectionDetailDto {
  error_code: string;
  message: string;
  reasons: string[];
  hidden_anchor_violations?: string[];
  check_c8_report?: CheckC8VerificationReportDto;
  ocr_spend_rupees: number;
  saved_bytes: number;
}

export interface TemplateUploadSuccessDto {
  asset: CorporateTemplateAssetDto;
  active_pack: TemplatePackBindingDto;
  coalesced_split_runs_count: number;
  ocr_spend_rupees: number;
}

export interface StationeryPreviewRenderDto {
  preview_id: string;
  pack_sha256: string;
  page_count: number;
  render_ms: number;
  renderer_engine: string;
  utf8_symbols_verified: string[];
  extracted_char_count: number;
  zero_truncation_verified: boolean;
  last_tag_verified: string | null;
  pdf_sha256: string;
  pdf_byte_size: number;
  docx_byte_size: number;
  xlsx_byte_size: number;
  active_docx_tier: TemplateResolutionTierCode;
  active_html_tier: TemplateResolutionTierCode;
  rendered_at_utc: string;
  page_image_urls: string[];
  download_urls: {
    pdf: string;
    docx: string;
    xlsx: string;
  };
}

export type CorpusMorphologyArchetypeCode =
  | "M1_POSITIONAL_SLOT_CHAIN"
  | "M2_DISCRETE_CATALOG_SKU"
  | "M3_ETO_QUESTIONNAIRE_SYSTEM"
  | "M4_COUPLED_PEER_ASSEMBLY"
  | "M5_BRANCHING_HOST_SUBGRAMMAR"
  | "M6_PARTNER_OEM_TUPLE_REF";

export interface SpatialProvenanceRefDto {
  artifact_id: string | null;
  filename: string;
  page_number: number;
  anchor_id: string | null;
  bbox_bps: {
    x0_bps: number;
    y0_bps: number;
    x1_bps: number;
    y1_bps: number;
  };
  premise_sha256: string;
}

export interface CatalogStudioStageReadinessDto {
  vertical_pack_bound: boolean;
  active_pack_ref: string | null;
  all_packs_ratified: boolean;
  stationery_c8_passed: boolean;
  stationery_verified_anchors: number;
  stationery_required_anchors: number;
  statutory_cert_count: number;
  expired_or_revoked_cert_count: number;
  expiring_soon_cert_count: number;
  safety_red_queue_count: number;
  steward_amber_queue_count: number;
  pending_pack_proposal_count: number;
  pending_normative_draft_count: number;
  unpinned_hydrotest_count: number;
  open_safety_conflict_count: number;
  unsigned_safety_envelope_count: number;
  open_diagnostic_count: number;
  open_brochure_gap_count: number;
  material_pick_order_preview: string[];
}

export interface CadGeometryCapabilitiesDto {
  has_affine_span: boolean;
  has_pad_tiler: boolean;
  has_chamber_split: boolean;
  has_coupled_stackup: boolean;
}

export interface RollingBuildWorkspaceSummaryDto {
  tenant_id: string;
  build_id: string;
  build_state: string;
  extractor_consumer_group: string;
  active_epoch_code: string | null;
  active_epoch_merkle_root: string | null;
  compiled_family_count: number;
  gate_g2_verified_count: number;
  oem_tuple_row_count: number;
  open_red_conflict_count: number;
  pending_outbox_count: number;
  pending_dirty_family_count: number;
  committed_cohort_slice_count?: number;
  uncommitted_staged_slice_count?: number;
  is_persisted_build?: boolean;
  stage_readiness?: CatalogStudioStageReadinessDto;
  progress_seq: number;
  updated_at_utc: string;
}

export interface CompiledFamilyExplorerCardDto {
  family_code: string;
  variant_partition_key: string;
  display_title: string;
  authority_tier: string;
  morphology_archetype: CorpusMorphologyArchetypeCode;
  printed_prefix_token: string;
  slot_count: number;
  discrete_sku_count: number;
  eto_field_count: number;
  oem_row_count: number;
  must_attach_barrier_count: number;
  gate_g2_passed: boolean;
  gate_g2_passed_samples: number;
  gate_g2_total_samples: number;
  open_conflict_count: number;
  primary_provenance: SpatialProvenanceRefDto | null;
  proposer_entra_oid?: string | null;
}

export interface MorphologySlotOptionAstDto {
  code_token: string;
  display_label: string;
  provenance: SpatialProvenanceRefDto | null;
}

export interface MorphologySlotAstDto {
  slot_id: string;
  lexorank_order: string;
  slot_label: string;
  options: MorphologySlotOptionAstDto[];
  is_branch_discriminator: boolean;
  branch_tail_slots: Record<string, MorphologySlotAstDto[]>;
}

export interface DiscreteCatalogSkuAstDto {
  sku_code: string;
  description: string;
  attributes: Record<string, string>;
  provenance: SpatialProvenanceRefDto | null;
}

export interface EtoQuestionnaireFieldAstDto {
  field_id: string;
  question_label: string;
  allowed_values: string[];
  mandatory: boolean;
}

export interface CompiledFamilyMorphologyAstDto {
  family_code: string;
  variant_partition_key: string;
  display_title: string;
  authority_tier: string;
  morphology_archetype: CorpusMorphologyArchetypeCode;
  printed_prefix_token: string;
  slot_delimiter: string;
  coupled_join_operator: string;
  use_common_host_slots: boolean;
  fallback_text_synth_enabled: boolean;
  slots: MorphologySlotAstDto[];
  peer_family_code: string | null;
  peer_prefix_token: string | null;
  peer_slots: MorphologySlotAstDto[];
  discrete_skus: DiscreteCatalogSkuAstDto[];
  eto_fields: EtoQuestionnaireFieldAstDto[];
  primary_provenance: SpatialProvenanceRefDto | null;
  ast_sha256: string;
}

export interface GateG2SampleWitnessDto {
  sample_index: number;
  source_assignment: Record<string, string>;
  encoded_representation: string;
  parsed_assignment: Record<string, string>;
  matched: boolean;
}

export interface GateG2BijectiveProofReportDto {
  family_code: string;
  morphology_archetype: CorpusMorphologyArchetypeCode;
  total_samples: number;
  passed_samples: number;
  passed: boolean;
  samples: GateG2SampleWitnessDto[];
}

export interface OemBarrierCouplingSpecDto {
  companion_device_code: string;
  companion_display_name: string;
  coupling_disposition: "MUST_ATTACH" | "OPTIONAL_ACCESSORY" | "FORBIDDEN_COMBINATION";
  safety_rationale: string;
  trigger_condition_expr: string;
  provenance: SpatialProvenanceRefDto | null;
}

export interface CompiledOemOperatingTupleDto {
  oem_row_id: string;
  family_code: string;
  variant_partition_key: string;
  oem_brand_name: string;
  oem_model_code: string;
  instrument_principle: string;
  pressure_basis_kind:
    | "ATMOSPHERIC_VENTED_ONLY"
    | "MAWP_OPERATING"
    | "HYDROSTATIC_TEST_ONLY"
    | "AMBIENT_OPERATING_UNDERATED";
  p_min_bar_g: string;
  p_max_bar_g: string;
  t_min_c: string;
  t_max_c: string;
  sg_min: string | null;
  sg_max: string | null;
  ingress_protection: string | null;
  ex_temperature_class: string | null;
  tuple_attributes: Record<string, unknown>;
  barrier_couplings: OemBarrierCouplingSpecDto[];
  provenance: SpatialProvenanceRefDto | null;
  row_sha256: string;
}

export interface ReconciliationConflictTicketDto {
  ticket_id: string;
  family_code: string;
  variant_partition_key: string;
  authority_domain: string;
  field_key: string;
  conflict_code: string;
  severity: "RED_BLOCKING" | "AMBER_ADVISORY";
  status: "OPEN" | "RESOLVED_BY_STEWARD" | "AUTO_SUPERSEDED";
  conservative_floor_value: unknown;
  competing_claims: Array<Record<string, unknown>>;
  resolved_by_oid: string | null;
  resolved_pin_id: string | null;
  resolution_note: string | null;
}

export interface ExtractedDependencyEdgeDto {
  from_family_code: string;
  to_family_code: string;
  dependency_kind: string;
  rationale: string;
}

export interface CompiledFamilySourceSliceDto {
  slice_id: string;
  artifact_id: string | null;
  filename: string;
  c_tier: string;
  slice_role: string;
  market_scope: string;
  page_number: number;
  anchor_id: string | null;
  bbox_bps: {
    x0_bps: number;
    y0_bps: number;
    x1_bps: number;
    y1_bps: number;
  };
  unit_indices: number[];
}

export type MorphologyGraphModeCode = "ATLAS_5B" | "LIVE_REASONING" | "UAT_DIFF";

export interface DecodeModelCodeSlotDiffDto {
  slot_id: string;
  slot_label: string;
  decoded_token: string;
  expected_token: string;
  matched: boolean;
}

export interface DecodeModelCodeResponseDto {
  valid: boolean;
  family_code: string;
  morphology_archetype: CorpusMorphologyArchetypeCode;
  canonical_encoded: string | null;
  parsed_assignment: Record<string, string>;
  error: string | null;
  expected_valid?: boolean | null;
  expected_error?: string | null;
  slot_diffs: DecodeModelCodeSlotDiffDto[];
}

export interface EvaluateOemDutyResponseDto {
  admissible_matches: Array<{
    oem_model_code: string;
    oem_brand_name: string;
    mandatory_companions: OemBarrierCouplingSpecDto[];
  }>;
  rejected_candidates: Array<{
    oem_model_code: string;
    blame_codes: string[];
  }>;
}

export interface CompiledFamilyExplorerDetailDto {
  build_id: string;
  family_code: string;
  variant_partition_key: string;
  display_title: string;
  authority_tier: string;
  morphology_ast: CompiledFamilyMorphologyAstDto;
  gate_g2_report: GateG2BijectiveProofReportDto;
  oem_tuples: CompiledOemOperatingTupleDto[];
  reduced_domains: Record<string, Record<string, unknown>>;
  domain_provenance: Record<string, SpatialProvenanceRefDto>;
  conflict_tickets: ReconciliationConflictTicketDto[];
  dependency_edges: ExtractedDependencyEdgeDto[];
  source_slices?: CompiledFamilySourceSliceDto[];
  cad_geometry_capabilities?: CadGeometryCapabilitiesDto | null;
  proposer_entra_oid?: string | null;
}

export interface CompilerDrainRunReportDto {
  tenant_id: string;
  build_id: string;
  consumer_group: string;
  outbox_events_claimed: number;
  outbox_events_applied: number;
  outbox_events_skipped_idempotent: number;
  bootstrap_seeded_slices: number;
  dirty_families_lowered: number;
  compiled_family_count: number;
  gate_g2_verified_count: number;
  oem_tuple_row_count: number;
  open_red_conflict_count: number;
}

export interface CompilerFamiliesListResponseDto {
  workspace: RollingBuildWorkspaceSummaryDto;
  stage_readiness?: CatalogStudioStageReadinessDto;
  archetype_counts: Record<string, number>;
  tier_counts: Record<string, number>;
  families: CompiledFamilyExplorerCardDto[];
  can_run_compiler: boolean;
}

export type SafetyWhatIfSimulationMode =
  | "ALL"
  | "PT_ENVELOPE"
  | "CORROSION"
  | "BORE_AND_FLANGE"
  | "STATUTORY_COMPLIANCE";

export type SafetyWhatIfModeCode = SafetyWhatIfSimulationMode;

export interface NormativeSafetyPackStatusDto {
  pack_code: string;
  domain_label: string;
  title: string;
  bibliographic_citation: string;
  item_count: number;
  dataset_sha256: string;
  ratified: boolean;
  ratified_by_oid: string | null;
  worm_event_id: string | null;
  ratified_at_utc: string | null;
}

export interface HydrotestDivisorQueueItemDto {
  family_code: string;
  variant_partition_key: string;
  scope_tuple_key: string;
  scope_label: string;
  raw_test_pressure_label: string;
  raw_test_pressure_bar_g: string;
  t_max_c: string;
  recommended_min_divisor: string;
  pinned_divisor: string | null;
  pinned_override_p_max_bar_g: string | null;
  effective_mawp_bar_g: string | null;
  premise_bbox_sha256: string;
  provenance: SpatialProvenanceRefDto | null;
}

export interface CertificateExpiryBannerItemDto {
  cert_id: string;
  cert_number: string;
  jurisdiction_code: string;
  issuing_notified_body: string;
  lifecycle_status: string;
  valid_until_date: string | null;
  days_remaining: number | null;
  alert_band:
    | "RED_EXPIRED_OR_REVOKED"
    | "URGENT_30D_AMBER"
    | "WARNING_60D_AMBER"
    | "ACTIVE_CLEAR_GREEN";
  covered_families: string[];
}

export interface CertificateExpiryBannerSummaryDto {
  evaluation_date_utc: string;
  expired_or_revoked_red_count: number;
  expiring_30d_urgent_count: number;
  expiring_60d_amber_count: number;
  active_clear_green_count: number;
  items: CertificateExpiryBannerItemDto[];
}

export interface ChemicalSpeciesCatalogItemDto {
  species_id: string;
  canonical_name: string;
  cas_registry_number: string | null;
  regime_flags: string[];
}

export interface SafetyStudioOverviewDto {
  can_safety_approve: boolean;
  normative_packs: NormativeSafetyPackStatusDto[];
  all_packs_ratified: boolean;
  divisor_queue: HydrotestDivisorQueueItemDto[];
  physics_and_statutory_conflicts: ReconciliationConflictTicketDto[];
  certificate_expiry_banner: CertificateExpiryBannerSummaryDto;
  lowered_leaf_c2_family_count: number;
  dt04_verified_states: number;
  dt05_verified_states: number;
  available_species: ChemicalSpeciesCatalogItemDto[];
}

export interface RatifySafetyPacksResponseDto {
  ratified_packs: string[];
  worm_event_id: string;
  ed25519_sig_hex: string;
  lowered_family_partitions: number;
  unpinned_hydrotest_count: number;
}

export interface PinHydrotestDivisorResponseDto {
  overlay_id: string;
  family_code: string;
  scope_tuple_key: string;
  pinned_divisor: string;
  effective_mawp_bar_g: string | null;
  worm_event_id: string;
  ed25519_sig_hex: string;
}

export interface ResolveSafetyConflictResponseDto {
  ticket_id: string;
  overlay_id: string;
  family_code: string;
  resolved_value: unknown;
  worm_event_id: string;
}

export interface UpsertStatutoryCertificateResponseDto {
  certificate: Record<string, unknown>;
  blast_radius: {
    cert_id: string;
    impacted_families: string[];
    impacted_grant_count: number;
  };
  worm_event_id: string;
  ed25519_sig_hex: string;
}

export interface SafetyWhatIfResponseDto {
  mode: SafetyWhatIfModeCode;
  family_code: string;
  available_scopes?: string[];
  pt_verdict?: {
    status: string;
    effective_p_min_bar_g: string | null;
    effective_p_max_bar_g: string | null;
    effective_z1_t_max_c: string | null;
    effective_z2_t_max_c: string | null;
    mandatory_modifiers: string[];
    bottlenecks: Array<{
      blame_code: string;
      governing_source: string;
      observed_value: string;
      allowed_limit: string;
      detail: string;
    }>;
  };
  corrosion_verdict?: {
    overall_verdict: string;
    role_results: Array<{
      wetted_role: string;
      evaluated_material_code: string;
      verdict_state: string;
      degradation_mechanism: string;
      guard_code: string;
      citation_ref: string;
      legal_upgrade_targets: string[];
    }>;
    required_guards: string[];
  };
  evaluated_option?: Record<string, unknown>;
  available_options?: Array<Record<string, unknown>>;
  clearance_verdict?: {
    passed: boolean;
    modality: string;
    attention: string;
    effective_throat_id_mm: string | null;
    required_throat_id_mm: string;
    radial_clearance_margin_mm: string | null;
    guard_codes: string[];
    remedies: Array<{
      tier_rank: number;
      remedy_kind: string;
      target_code: string;
      engineering_instruction: string;
    }>;
    detail: string;
  };
  statutory_verdict?: {
    admissible: boolean;
    modality: string;
    attention: string;
    evidence_state: string;
    matched_grant_id: string | null;
    matched_cert_number: string | null;
    days_until_expiry: number | null;
    mandatory_gland_tokens: string[];
    requires_safe_area_is_barrier: boolean;
    promoted_ibr_cousin_families: string[];
    witness_notes: string[];
    blame_codes: string[];
    detail: string;
  };
}

export type MaterialTrackGroupCode =
  | "METALLIC_CS"
  | "METALLIC_SS"
  | "POLYMER_OR_LINED"
  | "EXOTIC_ALLOY";

export type FamilyDefaultMaterialTrackCode =
  | "BOILER_OR_CS_NATIVE"
  | "INDUSTRIAL_SS_NATIVE"
  | "SUMP_POLYMER_NATIVE";

export type LeadTimeTierCode = "STD_2_4_WKS" | "EXT_4_6_WKS" | "EXOTIC_8_12_WKS";

export type CostDriverKindCode =
  | "INCLUDED_IN_BASE"
  | "BASE_FAMILY_UNIT"
  | "PER_100MM_SPAN_RATE"
  | "MATERIAL_MULTIPLIER"
  | "CONNECTION_FIXED_ADDER"
  | "COMPLIANCE_OR_TEST_ADDER"
  | "SECTION_SPLIT_COUPLER_ADDER"
  | "COMPANION_ASSEMBLY_ADDER";

export interface MaterialCostProxyTierDto {
  material_code: string;
  display_label: string;
  material_track_group: MaterialTrackGroupCode;
  cost_proxy_rank: number;
  material_lexorank: string;
  lead_time_tier: LeadTimeTierCode;
  v2_material_multiplier_key: string;
}

export interface ApplicationFamilyRankDto {
  application_archetype_code: string;
  family_code: string;
  variant_partition_key: string;
  family_preference_rank: number;
  family_lexorank: string;
  family_default_material_track: FamilyDefaultMaterialTrackCode;
  base_sku_cost_code: string;
  per_100mm_span_hook_code: string | null;
}

export interface PricingHookDescriptorDto {
  sku_cost_code: string;
  cost_driver_kind: CostDriverKindCode;
  length_step_mm: number | null;
  adder_formula_hook_id: string | null;
  lead_time_tier: LeadTimeTierCode;
}

export interface SlotOptionPreferenceDto {
  family_code: string;
  variant_partition_key: string;
  slot_id: string;
  option_code_token: string;
  option_display_label: string;
  option_lexorank: string;
  cost_proxy_rank: number;
  slot_weight: number;
  rank_provenance_source: string;
  pricing_hook: PricingHookDescriptorDto;
}

export interface FluidEpistemicProfileDto {
  fluid_key: string;
  epistemic_regime: string;
  species_id: string | null;
  lexical_aliases: string[];
  allows_ambient_temp_default: boolean;
  ambient_default_t_min_c: string | null;
  ambient_default_t_max_c: string | null;
  plausible_conc_min_pct: string | null;
  plausible_conc_max_pct: string | null;
  min_sg_across_plausible_box: string | null;
  citation_note: string;
}

export interface PreferencesStudioOverviewDto {
  can_curate_preferences: boolean;
  selected_family_code: string;
  selected_partition: string;
  material_tiers: MaterialCostProxyTierDto[];
  application_ranks: ApplicationFamilyRankDto[];
  family_slot_preferences: SlotOptionPreferenceDto[];
  total_slot_preference_count: number;
  fluid_profiles: FluidEpistemicProfileDto[];
  drg_states_by_table: Record<string, number>;
  drg_total_unique_states: number;
  check_c7_passed: boolean;
  check_c7_diagnostics: string[];
}

export interface UpdateMaterialCostTierResponseDto {
  updated_tier: MaterialCostProxyTierDto;
  worm_event_id: string;
  ed25519_sig_hex: string;
}

export interface UpdateSlotOptionPreferenceResponseDto {
  updated_slot_preference: SlotOptionPreferenceDto;
  worm_event_id: string;
  ed25519_sig_hex: string;
}

export interface FluidHumilityRoleOutcomeDto {
  wetted_role: string;
  role_group: string;
  selected_material_or_token: string;
  modality: string;
  attention: string;
  action: string;
  offer_clause_code: string;
  matched_rule_id: string;
  triggered_hazard_species: string[];
}

export interface FluidHumilityReportDto {
  raw_fluid_text: string;
  resolved_fluid_key: string;
  fluid_regime: string;
  interval_dominance: {
    state: string;
    dominant_min_cost_material: string | null;
    cheapest_partial_material: string | null;
    split_boundary_conc_pct: string | null;
  };
  overall_attention: string;
  role_outcomes: FluidHumilityRoleOutcomeDto[];
  tq_prompts: string[];
  tq_messages: string[];
  fouling_advisories: Array<{
    media_flag: string;
    geometry_class: string;
    attention: string;
    advisory_code: string;
    recommended_alt_families: string[];
  }>;
}

export interface AdmissibleConeCandidateDto {
  family_code: string;
  model_code: string;
  wetted_material_code: string;
  is_partner_oem_tier_c3: boolean;
  family_application_rank: number;
  wetted_material_track_group: MaterialTrackGroupCode;
  explicit_buyer_deviation_count: number;
  open_world_escape_o_count: number;
  weighted_slot_cost_rank_sum: number;
  canonical_lexorank_signature: string;
  pricing_hooks: PricingHookDescriptorDto[];
}

export interface V2ParametricPricingKeyBundleDto {
  cluster_id: string;
  family_code: string;
  model_code: string;
  base_unit_cost_key: string;
  per_100mm_rate_key: string | null;
  material_multiplier_key: string;
  connection_adder_keys: string[];
  compliance_and_kit_adder_keys: string[];
  governing_lead_time_tier: LeadTimeTierCode;
}

export interface PreferencesWhatIfResponseDto {
  mode: "FLUID_HUMILITY" | "PREFERENCE_TIEBREAKER";
  family_code: string;
  sensing_geometry_class?: string;
  humility_report?: FluidHumilityReportDto;
  family_default_track?: string;
  preferred_track?: string;
  dt06_rule_id?: string;
  winner?: AdmissibleConeCandidateDto;
  v2_pricing_key_bundle?: V2ParametricPricingKeyBundleDto;
  objective_trace?: Array<{
    model_code: string;
    j_tuple: Array<number | string>;
  }>;
}

export interface LinkerCheckResultDto {
  check_code: string;
  title: string;
  passed: boolean;
  summary: string;
  diagnostics: string[];
}

export interface CanonicalFiveLeafMerkleDigestsDto {
  merkle_root_sha256: string;
  leaf_c1_ontology_and_lexical_sha256: string;
  leaf_c2_physics_and_standards_sha256: string;
  leaf_c3_verified_drg_and_gates_sha256: string;
  leaf_c4_preferences_hooks_templates_sha256: string;
  leaf_c5_provenance_worm_crucible_sha256: string;
}

export interface StaticCartridgeLinkerReportDto {
  all_passed: boolean;
  gate_g2_all_promoted_passed: boolean;
  promoted_family_count: number;
  quarantined_hold_family_count: number;
  total_drg_verified_states: number;
  drg_states_by_table: Record<string, number>;
  checks: LinkerCheckResultDto[];
  merkle_digests: CanonicalFiveLeafMerkleDigestsDto;
  recommended_canary_mode: "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM" | "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC";
  safety_cosign_required: boolean;
}

export interface ActiveEpochHeaderDto {
  epoch_id: string;
  epoch_code: string;
  merkle_root_sha256: string;
  sealed_at_utc: string;
}

export interface SafetyCosignRecordDto {
  safety_approver_oid: string;
  actor_display: string;
  worm_event_id: string;
  recorded_at_utc: string;
}

export interface EpochReleaseOverviewDto {
  workspace: RollingBuildWorkspaceSummaryDto;
  active_epoch: ActiveEpochHeaderDto | null;
  build_kind: string;
  suggested_epoch_code: string;
  promotion_ready: boolean;
  promotion_blockers: string[];
  quarantinable_graphic_families: string[];
  open_steward_conflicts?: ReconciliationConflictTicketDto[];
  unresolved_red_in_promoted: number;
  stale_overlays_in_promoted: number;
  template_pack_sha256: string;
  can_steward_seal: boolean;
  can_safety_cosign: boolean;
  safety_cosign_recorded: SafetyCosignRecordDto | null;
  linker_report: StaticCartridgeLinkerReportDto;
  latest_canary_receipt?: CanaryEvaluationReceiptDto | null;
}

export interface Dev55CaseDiffItemDto {
  canonical_case_id: string;
  item_label: string;
  family_code: string;
  baseline_model_code: string;
  candidate_model_code: string;
  ground_truth_model_code: string;
  baseline_score_bps: number;
  candidate_score_bps: number;
  delta_bps: number;
  safety_passed: boolean;
}

export interface CanaryEvaluationReceiptDto {
  canary_receipt_id: string;
  tenant_id: string;
  candidate_build_id: string;
  baseline_epoch_id: string | null;
  baseline_epoch_code: string | null;
  canary_mode: "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM" | "MODE_B2_NEURAL_LIFT_PLUS_SYMBOLIC" | string;
  is_emergency_hotfix: boolean;
  dev55_case_count: number;
  dev55_baseline_score_bps: number;
  dev55_candidate_score_bps: number;
  dev55_delta_bps: number;
  dev55_item_diffs: Dev55CaseDiffItemDto[];
  holdout30_case_count: number;
  masked_holdout_baseline_bps: number;
  masked_holdout_candidate_bps: number;
  masked_holdout_delta_bps: number;
  masked_holdout_delta_pct_str: string;
  candidate_safety_violations: number;
  gate_passed: boolean;
  block_reasons: string[];
  duration_ms: number;
  billed_micro_inr: number;
  receipt_jcs_sha256: string;
  worm_governance_event_id: string | null;
  evaluated_at_utc: string;
}

export interface PrecedentMiningRunDto {
  mining_run_id: string;
  build_id: string | null;
  split_manifest_sha256: string;
  inspected_dev55_case_ids: string[];
  blocked_non_dev_attempts: number;
  holdout_bytes_read: number;
  staged_dialect_count: number;
  brochure_gap_count: number;
  purged_legacy_synonym_count: number;
  run_jcs_sha256: string;
  worm_governance_event_id: string | null;
  executed_at_utc: string;
}

export interface StagedDialectCandidateDto {
  dialect_candidate_id: string;
  mining_run_id: string;
  source_alias_phrase: string;
  target_canonical_concept_id: string;
  target_namespace: string;
  proposed_fidelity_alpha: string;
  supporting_exogenous_case_ids: string[];
  distinct_case_count: number;
  review_status: "STAGED_AWAITING_STEWARD" | "RATIFIED_FOR_CANARY" | "REJECTED_BY_STEWARD";
  ratified_by_entra_oid: string | null;
  review_rationale: string | null;
  worm_governance_event_id: string | null;
}

export interface BrochureGapTicketDto {
  gap_ticket_id: string;
  mining_run_id: string;
  exogenous_case_id: string;
  inferred_family_code: string;
  unmatched_historical_model_code: string;
  missing_token_or_pattern: string;
  resolution_disposition:
    | "OPEN_INSPECT_BROCHURE"
    | "RESOLVED_BROCHURE_FOOTNOTE_ANCHORED"
    | "CLASSIFIED_LEGACY_OBSOLETE_SPARE"
    | "DISMISSED_HISTORICAL_ESTIMATOR_TYPO";
  resolved_by_entra_oid: string | null;
  resolution_note: string | null;
  worm_governance_event_id: string | null;
}

export interface AnchorShiftRebaseReportDto {
  rebase_receipt_id: string;
  tenant_id: string;
  family_code: string;
  prior_artifact_id: string | null;
  new_artifact_id: string;
  rebased_anchor_count: number;
  unchanged_unit_sha_count: number;
  dirty_changed_unit_count: number;
  ocr_spend_micro_inr: number;
  elapsed_ms: number;
  receipt_jcs_sha256: string;
  created_at_utc: string;
}

export interface PrecedentInboxOverviewDto {
  can_curate_precedents?: boolean;
  mining_runs?: PrecedentMiningRunDto[];
  dialect_candidates?: StagedDialectCandidateDto[];
  brochure_gap_tickets?: BrochureGapTicketDto[];
  anchor_shift_rebases?: AnchorShiftRebaseReportDto[];
}

export interface EmergencyHotfixForkReceiptDto {
  hotfix_epoch_id: string;
  hotfix_epoch_code: string;
  hotfix_merkle_root_sha256: string;
  target_family_code: string;
  pinned_safety_divisor: string;
  paused_feature_build_id: string;
  rebased_feature_build_id: string;
  canary_receipt: CanaryEvaluationReceiptDto;
  worm_governance_event_id: string;
  completed_in_ms: number;
}

export interface QuarantineGraphicHoldsReceiptDto {
  build_id: string;
  quarantined_families: string[];
  worm_event_id: string;
  ed25519_sig_hex: string;
}

export interface ResolveStewardGrammarConflictReceiptDto {
  ticket_id: string;
  overlay_id: string;
  family_code: string;
  resolved_value: unknown;
  worm_event_id: string;
}

export interface EpochSealReceiptDto {
  epoch_id: string;
  epoch_code: string;
  sealed_build_id: string;
  next_cow_build_id: string;
  merkle_root_sha256: string;
  merkle_digests: CanonicalFiveLeafMerkleDigestsDto;
  promoted_family_count: number;
  quarantined_hold_family_count: number;
  drg_verified_states: number;
  regime6_synonym_count: number;
  regime6_retrieval_chunk_count: number;
  worm_event_id: string;
  ed25519_sig_hex: string;
  sealed_at_utc: string;
}

export interface ModelSlotBindingDto {
  plane_quota_pool: "SUPPLY_BATCH_25PCT_POOL" | "DEMAND_LIVE_75PCT_POOL" | string;
  logical_slot: string;
  provider_vendor: string;
  azure_region: string;
  azure_geography: string;
  deployment_sku: string;
  deployment_name: string;
  model_family_lineage: string;
  pinned_model_version: string;
  tpm_quota_limit: number;
  rate_card_id: string;
  embedding_dimensions: number | null;
  zdr_abuse_opt_out_enabled: boolean;
  cache_model_epoch_fingerprint: string;
}

export interface ModelResidencyOverviewDto {
  tenant_id: string;
  binding_count?: number;
  supply_batch_binding_count?: number;
  demand_live_binding_count?: number;
  supply_batch_tpm_total?: number;
  demand_live_tpm_total?: number;
  critic_diversity_tier?: string;
  sealed_embedding_space_id?: string;
  all_india_regional_standard?: boolean;
  all_supply_slots_india_regional?: boolean;
  bindings?: ModelSlotBindingDto[];
  slot_bindings?: ModelSlotBindingDto[];
}

export interface ModelResidencySelfTestDto {
  passed: boolean;
  global_standard_confidential_blocked: boolean;
  global_block_reason: string;
  supply_touching_demand_75pct_pool_blocked: boolean;
  critic_diversity_tier: string;
  sealed_embedding_space_id: string;
  binding_count: number;
}

export interface CrossSliceJoinEdgeDto {
  edge_id: string;
  host_family_code: string;
  target_family_code: string;
  link_mode: string;
  attachment_policy: string;
  physics_boundary_kind: string;
  mount_slot_lexorank: string | null;
  composite_delimiter: string;
  min_instances: number;
  max_instances: number;
  link_status: string;
  compatibility_drg_model_code: string | null;
}

export interface OverlayCitationBadgeDto {
  overlay_id: string;
  family_code: string;
  target_field_path: string;
  brochure_hover_anchor_id: string | null;
  steward_role_badge: string;
  rationale_summary: string;
  ed25519_sig_prefix16: string;
}

export interface GuildStepCheckpointViewDto {
  step_code: string;
  step_status: string;
  cegar_turns_used: number;
  completed_at_utc: string | null;
  step_summary: Record<string, unknown>;
}

export interface GuildStageStepTelemetryDto {
  step_code: string;
  status: "IDLE" | "QUEUED" | "RUNNING" | "VERIFIED" | "BLOCKED";
  completed_slices: number;
  active_slices: number;
  failed_slices: number;
  last_updated_utc?: string | null;
}

export interface GuildAnchorRefDto {
  anchor_id: string;
  unit_index: number;
  bbox_bps: Record<string, number>;
}

export interface FamilyGuildTraceSummaryDto {
  family_code: string;
  variant_partition_key: string;
  slice_id: string;
  engine_provenance: string;
  run_status: string;
  trace_id: string | null;
  cegar_turns_total: number;
  steps: GuildStepCheckpointViewDto[];
  anchor_refs: GuildAnchorRefDto[];
}

export interface GuildStudioOverviewDto {
  tenant_id: string;
  consumer_group: string;
  residency: ModelResidencyOverviewDto;
  cross_slice_joins: CrossSliceJoinEdgeDto[];
  join_dag_c1_c2_passed: boolean;
  join_dag_errors: string[];
  composite_gate_g2_passed: boolean;
  composite_gate_g2_samples: number;
  rtd_with_tw_shield_directive: Record<string, unknown>;
  safety_envelope_approvals: Array<Record<string, unknown>>;
  unparseable_clause_tickets: Array<Record<string, unknown>>;
  active_overlays: OverlayCitationBadgeDto[];
  stage_telemetry?: GuildStageStepTelemetryDto[];
  family_traces?: FamilyGuildTraceSummaryDto[];
  rebase_receipts: Array<{
    case: string;
    verdict: string;
    requires_safety_approver: boolean;
  }>;
}

export interface CadAndPadSimulationDto {
  family_code: string;
  pad_tiling: {
    status: string;
    gauge_body_count: number;
    sections_per_gauge: number;
    module_size_code: string;
    body_length_mm: string;
    total_visible_mm: string;
    each_end_nipple_mm: string;
    clear_window_intervals_mm: Array<{ z_start_mm: string; z_end_mm: string }>;
    blind_web_intervals_mm: Array<{ z_start_mm: string; z_end_mm: string }>;
    blind_web_setpoint_collisions_mm: string[];
  } | null;
  affine_span: {
    admissible: boolean;
    visibility_mm: string;
    veto_code: string | null;
  };
  chamber_split: {
    section_count: number;
    section_lengths_mm: string[];
    intermediate_coupler_joints: number;
    support_brackets: number;
    reed_chain_continuous?: boolean;
    mgt_reed_chain_continuous?: boolean;
  };
  coupled_tw_stackup: {
    admissible: boolean;
    sensor_il_mm: string;
    sensor_tl_mm: string;
    error: string | null;
  };
  v2_cost_driver_vector: Record<string, unknown>;
  c3_c8_errors: string[];
}

export interface CustomEngineeringSandboxEvalDto {
  family_code: string;
  substrate_token: string;
  operating_temp_c: string;
  escape_evaluation: {
    escape_admissible: boolean;
    blocked_by_hard_safety_veto: boolean;
    blocked_reason: string | null;
    triggered_escapes: Array<{
      rule_code: string;
      target_slot_id: string;
      bound_token: string;
      escalation_tier: string;
      mandatory_review_reason: string;
      factory_checklist_prompts: string[];
      brochure_anchor_id: string;
    }>;
    requires_rnd_signoff_before_s8: boolean;
  };
  ratified_custom_engineering_signed: boolean;
  stage_s8_issuance_allowed: boolean;
  overlay_citation_badges: OverlayCitationBadgeDto[];
}

export interface ClientReferencePackEnvelopeDto {
  tenant_id: string;
  active_epoch_seq: number;
  merkle_root_sha256: string;
  weak_etag: string;
  contains_commercial_rates: boolean;
  contains_holdout_eval_cases: boolean;
  payload_gzip_bytes_len: number;
}

export interface ActiveReferencePackResponseDto {
  envelope: ClientReferencePackEnvelopeDto;
  pack: Record<string, unknown> | null;
}

export interface ReferenceDeskSolveResponseDto {
  chosen_family_code: string;
  solved_model_code: string;
  verdict_level: "GREEN" | "AMBER" | "CALIBRATED_AMBER_ABSTAIN" | "RED_VETO" | string;
  mode_strict_rfq: boolean;
  market_channel_code?: string;
  channel_defaults?: {
    channel_code: string;
    packing_spec_code: string;
    inspection_plan_code: string;
    warranty_months: number;
    statutory_regime_codes: string[];
  };
  effective_slots: Record<string, string>;
  attached_companions: string[];
  split_summary: string | null;
  warnings_and_notes: string[];
  cited_brochure_pages: string[];
  brownfield_resolution: {
    legacy_family_prefix: string;
    lifecycle_state: string;
    interchangeability_class: string;
    supply_intent: string;
    offered_modern_family_or_kit_code: string | null;
    remapped_slots: Record<string, string>;
    escalation_severity: string;
    mandatory_offer_crossref_note: string;
    abstained_reason: string | null;
  } | null;
  progressive_panels: {
    morphology_kind: string;
    show_hazardous_ex_controls_l0: boolean;
    show_ibr_cousin_banner_l0: boolean;
    show_glass_pad_tiler_l2: boolean;
    show_multi_section_split_l2: boolean;
    show_coupled_tw_stackup_l2: boolean;
    show_oem_mandatory_relay_badge_l0: boolean;
  };
  top_greenfield_candidates: string[];
}

export interface ManualQuoteDraftDto {
  draft_quote_id: string;
  tenant_id: string;
  root_enquiry_id: string;
  revision_seq: number;
  is_latest_active_revision: boolean;
  pinned_epoch_sha256: string;
  pinned_activation_seq: number;
  valid_until_date: string;
  provenance_origin: string;
  market_channel_code: string;
  consultant_profile_id: string | null;
  buyer_account_profile_id: string | null;
  quote_lifecycle_stage: string;
  line_items_and_deltas_json: Array<Record<string, unknown>>;
  offer_deviation_clauses: string[];
  engineer_entra_oid: string;
  settled_worm_sig_hex: string | null;
  settled_at_utc: string | null;
  created_at_utc: string;
}

export interface RuleSentencePillProjectionDto {
  family_code: string;
  intent_kind:
    | "BLOCK_INCOMPATIBLE_COMBO"
    | "CLAMP_PROCESS_OR_SPAN_BOUND"
    | "ADD_MANDATORY_NOTE_OR_OPTION"
    | "REQUIRE_COMPANION_INSTRUMENT"
    | "INVITE_CUSTOM_ESCAPE_O"
    | string;
  slot_conditions: Array<{
    slot_id: string;
    is_negated_except: boolean;
    selected_tokens: string[];
  }>;
  threshold_conditions: Array<{
    source_var_key: string;
    operator: string;
    threshold_value: string;
    unit_symbol: string;
  }>;
  consequent_note_or_token: string;
  target_or_blame_slot_ids: string[];
  eligible_substrate_tokens: string[];
  adds_mandatory_slot_token: boolean;
}

export interface RuleBoundaryWitnessCaseDto {
  witness_label: string;
  sample_inputs_summary: string;
  rule_fires: boolean;
  resulting_outcome_text: string;
}

export interface PendingOrActiveStewardOverlayDto {
  overlay_id: string;
  tenant_id: string;
  family_code: string;
  variant_partition_key: string;
  authority_domain: string;
  overlay_domain: string;
  premise_mode: string;
  target_field_path: string;
  is_safety_widening_or_bound: boolean;
  lifecycle_state: string;
  rebase_state: string;
  proposer_entra_oid: string;
  safety_countersigner_entra_oid: string | null;
  safety_countersign_ed25519_sig_hex: string | null;
  roles_exercised: string[];
  sentence_pill: RuleSentencePillProjectionDto;
  refined_bucket_tokens: string[];
  created_at_utc: string;
}

export interface FieldRuleNominationDto {
  nomination_id: string;
  tenant_id: string;
  trigger_origin: string;
  target_promotion_scope: string;
  target_partner_profile_id: string | null;
  partner_code: string | null;
  candidate_kind: string;
  pattern_fingerprint_sha256: string;
  family_code: string;
  sanitized_trigger_summary: string;
  proposed_pill_or_alias_json: Record<string, unknown>;
  distinct_project_ids: string[];
  distinct_project_count: number;
  distinct_engineer_count: number;
  distinct_won_po_count: number;
  temporal_span_days: number;
  short_window_burst_warning: boolean;
  review_status: string;
  created_at_utc: string;
}

export interface CatalogFeedbackNoteDto {
  feedback_note_id: string;
  tenant_id: string;
  active_epoch_sha256: string;
  family_code: string;
  feedback_kind: string;
  note_summary: string;
  deep_link_state_hash: string | null;
  submitted_by_entra_oid: string;
  submitted_by_display: string;
  triage_status: string;
  created_at_utc: string;
}

export interface BackupPoolRosterHealthDto {
  active_steward_count: number;
  active_safety_approver_count: number;
  healthy_two_key_continuity: boolean;
  warnings: string[];
  personas: Array<{
    persona_key: string;
    display_name: string;
    entra_oid: string;
    roles: string[];
    organizational_title: string;
  }>;
}

export interface PendingEpochPromotionProposalDto {
  proposal_id: string;
  tenant_id: string;
  candidate_state_sha256: string;
  seal_event_kind: string;
  proposer_entra_oid: string;
  proposer_display_name: string;
  required_lane: string;
  staged_at_utc: string;
}

export interface SupplyStudioGovernanceOverviewDto {
  tenant_id: string;
  zero_inbox_healthy: boolean;
  safety_red_queue_count: number;
  steward_amber_queue_count: number;
  pending_safety_overlays: PendingOrActiveStewardOverlayDto[];
  pending_epoch_proposal?: PendingEpochPromotionProposalDto | null;
  active_overlays: PendingOrActiveStewardOverlayDto[];
  authoring_receipts: Array<Record<string, unknown>>;
  open_field_nominations: FieldRuleNominationDto[];
  open_feedback_notes: CatalogFeedbackNoteDto[];
  partner_profiles: Array<{
    partner_profile_id: string;
    profile_scope_kind: string;
    canonical_partner_code: string;
    partner_display_name: string;
    surface_match_aliases: string[];
    slot_preference_overrides: Record<string, string>;
    mandatory_notes: string[];
  }>;
  legacy_transducers: Array<{
    mapping_granularity: string;
    legacy_family_prefix: string;
    legacy_slot_id: string | null;
    legacy_token_code: string | null;
    lifecycle_state: string;
    target_modern_family_code: string | null;
    slot_token_remaps: Record<string, string>;
    interchangeability_class: string;
    fitment_delta_warning_note: string;
  }>;
  consumable_spare_kits: Array<{
    host_family_code: string;
    spare_kit_category: string;
    kit_code_template: string;
    kit_description_template: string;
    sizing_parameters_required: string[];
  }>;
  check_c9_passed: boolean;
  check_c9_errors: string[];
  fg09_seed_retirement_passed: boolean;
  client_reference_pack: {
    weak_etag: string;
    payload_gzip_bytes_len: number;
    contains_commercial_rates: boolean;
    contains_holdout_eval_cases: boolean;
  };
  backup_pool_roster: BackupPoolRosterHealthDto;
  promotion_seals: Array<{
    promotion_seal_id: string;
    activation_seq: number;
    seal_event_kind: string;
    governance_lane: string;
    in_flight_quote_mode: string;
    proposer_entra_oid: string | null;
    safety_approver_entra_oid: string | null;
    promoted_merkle_root_sha256: string | null;
    worm_governance_event_id: string | null;
    sealed_at_utc: string;
  }>;
}

export interface PendingWarmRollbackProposalDto {
  proposal_id: string;
  target_epoch_id: string;
  from_epoch_id: string | null;
  proposer_entra_oid: string;
  proposer_display_name: string;
  required_lane: string;
  staged_at_utc: string;
}

export interface SupplyClosureOverviewDto {
  tenant_profile: {
    tenant_id: string;
    tenant_slug: string;
    display_name: string;
    default_market_channel_code: string;
  };
  mount_health: {
    state: string;
    quote_plane_http_status: number;
    recovery_plane_http_status: number;
    failure_code: string | null;
  };
  keyring: Array<{
    key_id: string;
    lifecycle_state: string;
    environment_issuer_id: string;
    public_key_prefix: string;
  }>;
  warm_ring: Array<{
    cartridge_epoch_id: string;
    epoch_sha256: string;
    activation_seq: number;
    is_active: boolean;
    partition_attached: boolean;
    has_active_safety_recall: boolean;
    had_safety_tightening?: boolean;
    had_safety_widening?: boolean;
    open_quote_draft_refcount: number;
    worm_bundle_blob_uri: string;
  }>;
  pending_rollback_proposal?: PendingWarmRollbackProposalDto | null;
  canary_causal_receipt: {
    baseline_epoch_sha256: string;
    candidate_epoch_sha256: string;
    dev55_benign_equivalent_count: number;
    dev55_explained_count: number;
    dev55_unexplained_regression_count: number;
    holdout30_explained_count: number;
    holdout30_unexplained_regression_count: number;
    holdout30_safety_violation_count: number;
    holdout30_raw_score_delta_bps: number;
    promotion_eligible_standard: boolean;
    requires_dual_lane2_spec_evolution_override: boolean;
  };
  zero_history_crucibles: Array<{
    family_code: string;
    precedent_case_count: number;
    disposition: string;
    s1_nominal_passed: number;
    s2_boundary_passed: number;
    s3_safety_veto_passed: number;
    s4_humility_abstain_passed: number;
    isa20_dry_render_passed: number;
    synthetic_self_generated: boolean;
    sample_cards: Array<{
      probe_id: string;
      stratum: string;
      synthetic_buyer_prompt: string;
      expected_outcome_code: string;
      actual_outcome_code: string;
      passed: boolean;
    }>;
  }>;
  market_channel_lenses: Array<{
    channel_code: string;
    display_label: string;
    default_packing_spec_code: string;
    default_inspection_plan_code: string;
    default_warranty_months: number;
    default_statutory_regime_codes: string[];
    is_default_channel: boolean;
  }>;
  check_c10_market_lens_closure: {
    passed: boolean;
    default_channel_count: number;
    unknown_family_refs: string[];
  };
  finops_envelopes: {
    monthly_ceiling_micro_inr: number;
    daily_soft_cap_micro_inr: number;
    per_batch_cap_micro_inr: number;
    lane3_reserve_micro_inr: number;
    mtd_settled_spend_micro_inr: number;
    daily_settled_spend_micro_inr: number;
    band: string;
    max_worker_concurrency: number;
    remaining_standard_monthly_micro_inr: number;
    quote_plane_unaffected: boolean;
  };
  turnaround_sla: {
    tier: string;
    total_wall_seconds: number | null;
    human_pause_seconds: number | null;
    active_machine_seconds: number | null;
    sla_target_seconds: number;
    eta_remaining_seconds: number;
    compliance_state: string;
  };
  recall_radar_open_quotes: Array<{
    quote_id: string;
    buyer_name: string;
    issued_date: string;
    valid_until_date: string;
    families: string[];
    impacted_by_active_recall: boolean;
  }>;
  band_b_policy_plane?: {
    domain_count: number;
    leaf_policy_sha256: string;
    policies: Array<{
      policy_domain: string;
      market_profile_scope: string;
      policy_revision: number;
      policy_sha256: string;
    }>;
  };
  skill_playbooks_c11?: {
    passed: boolean;
    c5_skill_subtyping_closed: boolean;
    verified_playbook_count: number;
    total_reference_slice_count: number;
    leaf_skills_sha256: string;
    playbooks: Array<{
      skill_slug: string;
      display_title: string;
      target_guild_cell: string;
      stage1_manifest_tokens: number;
      stage2_sop_tokens: number;
      max_reasoning_cycles: number;
    }>;
  };
  verified_formulas?: Array<{
    family_code: string;
    formula_code: string;
    display_label: string;
    output_var_key: string;
    output_unit_symbol: string;
    ast_depth: number;
    formula_sha256: string;
    witness_count: number;
  }>;
  operator_synthesis_handoffs?: Array<{
    family_code: string;
    requested_operator_token: string;
    handoff_status: string;
    handoff_sha256: string;
  }>;
  distillation_governance?: {
    allow_anonymized_k3_distillation: boolean;
    is_nda_partner: boolean;
    candidate_pack_diff?: CandidatePackDiffSummaryDto | null;
  };
  available_vertical_packs?: AvailableVerticalPackDescriptorDto[];
  two_key_peer_signers?: TwoKeyPeerSignerIdentityDto[];
  engineer_routing_roster_count?: number;
  supply_batch_finops?: {
    supply_batch_mtd_micro_inr: number;
    supply_batch_cap_micro_inr: number;
    azure_di_ocr_mtd_micro_inr: number;
    azure_di_ocr_sub_cap_micro_inr: number;
  };
  emergency_brake?: {
    engaged: boolean;
    reason: string | null;
    reason_code?: string | null;
  };
}

export interface QuoteCommitFenceVerdictDto {
  export_commit_allowed: boolean;
  fast_path_seq_matched: boolean;
  blocked_line_numbers: number[];
  warning_line_numbers: number[];
  line_dispositions: Array<{
    line_number: number;
    tag_number: string;
    action: string;
    badge_code: string | null;
    remedy_hint: string | null;
  }>;
}

export type TemplateUploadOutcomeDto =
  | { ok: true; data: TemplateUploadSuccessDto }
  | { ok: false; status: number; rejection: TemplateUploadRejectionDetailDto };

export interface StationeryStudioApiActions {
  fetchOverview: (
    personaLens: PersonaLensSelection,
    marketProfileScope?: MarketProfileScopeCode
  ) => Promise<StationeryStudioOverviewDto>;
  uploadTemplate: (
    personaLens: PersonaLensSelection,
    params: {
      slotRole: TemplateArtifactSlotCode;
      marketProfileScope: MarketProfileScopeCode;
      file: File;
      autoBind?: boolean;
      expectedPackSha256?: string | null;
    }
  ) => Promise<TemplateUploadOutcomeDto>;
  bindTemplateSlot: (
    personaLens: PersonaLensSelection,
    payload: {
      template_slot_role: TemplateArtifactSlotCode;
      template_asset_id: string | null;
      market_profile_scope: MarketProfileScopeCode;
      expected_pack_sha256?: string | null;
    }
  ) => Promise<{ active_pack: TemplatePackBindingDto }>;
  renderPreview: (
    personaLens: PersonaLensSelection,
    params?: {
      marketProfileScope?: MarketProfileScopeCode;
      tagCount?: number;
    }
  ) => Promise<StationeryPreviewRenderDto>;
  fetchPreviewPageBlob: (
    personaLens: PersonaLensSelection,
    pageImageUrl: string,
    signal?: AbortSignal
  ) => Promise<Blob>;
  downloadStarterTemplate: (
    personaLens: PersonaLensSelection,
    slotRole: TemplateArtifactSlotCode
  ) => Promise<string>;
  downloadPreviewArtifact: (
    personaLens: PersonaLensSelection,
    downloadUrl: string,
    filename: string
  ) => Promise<void>;
}

export type FormulaSiUnitSymbolCode = "mm" | "bar" | "degC" | "dimensionless";

export type FormulaOperatorCode = "ADD" | "SUB" | "MUL" | "DIV" | "CLAMP" | "SQRT";

export interface RegisterFormulaExpressionPayloadDto {
  family_code: string;
  formula_code: string;
  display_label: string;
  output_var_key: string;
  output_unit_symbol: string;
  output_si_exponents: number[];
  variables: Array<{
    var_key: string;
    unit_symbol: string;
    si_exponents: number[];
    min_domain_value: string;
    max_domain_value: string;
  }>;
  root: Record<string, unknown>;
  provenance_anchor_id: string;
  source_equation_excerpt?: string;
  witness_verified_by_human?: boolean;
}

export interface UpsertSkillPlaybookPayloadDto {
  skill_slug: string;
  display_title: string;
  target_guild_cell: string;
  applicable_family_codes: string[];
  manifest_summary: string;
  hoare_sop_markdown: string;
  allowed_capability_ports: string[];
  guaranteed_output_slots?: string[];
  invoked_child_skill_slugs?: string[];
  max_reasoning_cycles: number;
  provenance_anchor_ids: string[];
}

export interface DemandRfqLineItemInputDto {
  line_number: number;
  tag_number: string;
  family_or_duty: string;
  fluid_name: string;
  operating_pressure_bar_g: string;
  operating_temp_c: string;
  center_to_center_mm: string;
  hazardous_area?: boolean;
  steam_or_boiler?: boolean;
}

export interface DemandRfqIntakeRequestDto {
  enquiry_reference: string;
  buyer_name: string;
  market_channel_code: string;
  consultant_code?: string | null;
  raw_rfq_text?: string;
  lines: DemandRfqLineItemInputDto[];
}

export interface DemandRfqSynthesizedLineDto {
  line_number: number;
  tag_number: string;
  family_code: string;
  solved_model_code: string;
  verdict_status: string;
  isa20_slots: Record<string, string>;
  attached_companions: string[];
  rfi_quarantine_reasons: string[];
  warnings: string[];
}

export type CommercialScopeModeCode =
  | "TECHNICAL_ONLY_QUOTED_SEPARATELY"
  | "COMMERCIAL_PRICED_ACTIVE";

export interface DemandRfqIntakeResponseDto {
  enquiry_reference: string;
  quote_id?: string;
  turn_id?: string;
  lifecycle_stage: string;
  composite_version_vector: {
    v_intake: number;
    v_compliance: number;
    v_bom: number;
    v_sourcing: number;
    v_pricing: number;
    v_terms: number;
    v_proposal: number;
  };
  commercial_scope_mode: CommercialScopeModeCode;
  scope_badge: string;
  requires_buyer_rfi: boolean;
  lines: DemandRfqSynthesizedLineDto[];
  notary_grant_id?: string | null;
}

export interface SupplyOccConflictDetailDto {
  code?: string;
  error_code?: string;
  expected_family_epoch?: number | null;
  observed_family_epoch?: number | null;
  expected_epoch_seq?: number | null;
  observed_epoch_seq?: number | null;
  family_code?: string | null;
  conflict_reason?: string | null;
  message?: string | null;
  server_snapshot?: Record<string, unknown> | null;
}

export interface OccRebaseConflictSnapshot {
  sourceLabel: string;
  familyCode: string | null;
  expectedEpoch: number | null;
  observedEpoch: number | null;
  message: string;
  serverSnapshot: Record<string, unknown> | null;
}

export type AdaptivePanelWidgetKind =
  | "NUMERIC_FORMULA_PREVIEW"
  | "DECISION_TABLE_MATRIX"
  | "STATUTORY_CERT_CHECKLIST"
  | "COUPLING_CLEARANCE_DIAGRAM"
  | "COUPLED_ACCESSORY_STACKUP"
  | "ENVELOPE_AND_RATING_CHECKER";

export interface CompilerDiagnosticProposalDto {
  proposal_id: string;
  family_code: string;
  diagnostic_code: string;
  severity: "RED" | "AMBER" | "INFO";
  widget_kind: AdaptivePanelWidgetKind;
  summary: string;
  evidence_anchor_id?: string | null;
  artifact_id?: string | null;
  page_number?: number | null;
  norm_bbox?: [number, number, number, number] | null;
  expected_family_epoch?: number | null;
  status: "OPEN" | "ACCEPTED" | "DISMISSED";
  widget_payload: Record<string, unknown>;
}

export interface CausalProofDagNodeDto {
  node_id: string;
  layer_kind: "RAW_PDF_ANCHOR" | "INFERENCE_RULE" | "PUBLISHED_SPEC";
  label: string;
  detail?: string;
  artifact_id?: string | null;
  page_number?: number | null;
  norm_bbox?: [number, number, number, number] | null;
}

export interface CausalProofDagEdgeDto {
  edge_id: string;
  from_node_id: string;
  to_node_id: string;
  relation_label: string;
}

export interface FamilyCausalProofDagDto {
  family_code: string;
  variant_partition_key: string;
  nodes: CausalProofDagNodeDto[];
  edges: CausalProofDagEdgeDto[];
  raw_json?: Record<string, unknown>;
}

export type SupplyAdvisoryMode =
  | "SCHEMA_QUERY"
  | "PRE_MUTATION_WHAT_IF"
  | "RULE_CRITIC";

export interface SupplyAdvisoryCitationDto {
  citation_id: string;
  artifact_id?: string | null;
  page_number?: number | null;
  anchor_id?: string | null;
  excerpt: string;
}

export interface SupplyAdvisoryResponseDto {
  advisory_id?: string;
  family_code: string;
  advisory_mode: SupplyAdvisoryMode;
  verdict_status: "VERIFIED_GROUNDED" | "UNVERIFIED_ABSTAIN";
  answer_markdown: string;
  abstain_reason?: string | null;
  citations: SupplyAdvisoryCitationDto[];
  simulated_diff?: Record<string, unknown> | null;
  critic_findings?: string[];
  committed_wal_lsn?: string | null;
}

export interface TriageReanalysisDiffCandidateDto {
  candidate_id: string;
  artifact_id: string;
  display_name?: string;
  prior_verdict: string;
  candidate_verdict: string;
  prior_confidence_bps: number;
  candidate_confidence_bps: number;
  reason_summary: string;
}

export interface TriageReanalysisDiffViewDto {
  reanalysis_run_id?: string;
  summary: {
    scanned_count: number;
    upgraded_count: number;
    downgraded_count: number;
    unchanged_count: number;
    ocr_spend_micro_inr: number;
  };
  candidate_diffs: TriageReanalysisDiffCandidateDto[];
}

export interface CrossSliceJoinDryRunResultDto {
  admissible?: boolean;
  passed?: boolean;
  latency_ms?: number;
  blocking_reasons?: string[];
  error_codes?: string[];
  diagnostics?: string[];
  coupling_preview?: Record<string, unknown> | null;
  requires_dual_key_override?: boolean;
  requires_z1_dual_key_on_revoke?: boolean;
}

export interface RecallBlastRadiusFamilyDto {
  family_code: string;
  affected_rule_ids: string[];
  impacted_quote_count: number;
  recall_reason: string;
}

export interface RecallBlastRadiusReportViewDto {
  build_id: string;
  impacted_family_count: number;
  impacted_open_quotes_count: number;
  affected_families: RecallBlastRadiusFamilyDto[];
}

export interface PavaCalibrationPointDto {
  raw_confidence_bps: number;
  calibrated_confidence_bps: number;
  sample_count: number;
}

export interface PavaCalibrationKnotDto {
  raw_min_bps?: number;
  raw_max_bps?: number;
  raw_confidence_bps?: number;
  calibrated_bps?: number;
  calibrated_confidence_bps?: number;
  sample_count?: number;
  svg_x_px?: number;
  svg_y_px?: number;
}

export interface SupplyPavaCalibrationMapDto {
  calibration_id?: string;
  ece_pre_bps: number;
  ece_post_bps: number;
  auto_commit_threshold_bps?: number;
  soft_review_threshold_bps?: number;
  abstain_threshold_bps?: number;
  monotone_non_decreasing?: boolean;
  points?: PavaCalibrationPointDto[];
  knots?: PavaCalibrationKnotDto[];
  ring0_thresholds_bps?: number[];
  sample_count?: number;
  fitted_at_utc?: string;
}

export interface SupplyPavaCalibrationOverviewDto {
  active_map: SupplyPavaCalibrationMapDto | null;
  history?: SupplyPavaCalibrationMapDto[];
  knots?: PavaCalibrationKnotDto[];
  ring0_thresholds_bps?: number[];
  verified_sample_count?: number;
  required_sample_count?: number;
  calibration_status?: string;
  advisory_message?: string | null;
}

export interface SupplyGovernanceProposalDto {
  proposal_id: string;
  tenant_id?: string;
  proposal_kind: string;
  target_ref: string;
  premise_state_sha256: string;
  payload_json?: Record<string, unknown>;
  justification: string;
  status: string;
  proposer_oid: string;
  proposer_display_name: string;
  countersigner_oid?: string | null;
  countersigner_display_name?: string | null;
  reject_reason?: string | null;
  created_at_utc?: string;
  expires_at_utc?: string;
  resolved_at_utc?: string | null;
}

export interface VerticalPackBindingDto {
  pack_code: string;
  pack_version: string;
  vertical_slug?: string;
  pack_semver?: string;
  display_name?: string;
  binding_status: "BOUND_ACTIVE" | "CANDIDATE" | "RETIRED";
  jcs_sha256?: string;
  pack_jcs_sha256?: string;
  ratification_worm_event_id?: string | null;
  ratified_by_dual_key?: boolean;
}

export interface OverlayRebaseReceiptViewDto {
  receipt_id: string;
  overlay_id: string;
  family_code: string;
  verdict: string;
  reason?: string | null;
}

// =============================================================================
// FR-01 / FR-02 / FR-03 / FR-04 / FR-07 Typed Governance & Standards Studio DTOs
// =============================================================================

export type DirectoryAccountKindCode = "MEMBER" | "EXTERNAL_GUEST";

export type WorkbenchUserOnboardingStateCode =
  | "NOT_ONBOARDED"
  | "ACTIVE"
  | "PENDING_TWO_TOUCH"
  | "REVOKED";

export type UserAccessProposalStatusCode =
  | "PENDING_COUNTERSIGN"
  | "RATIFIED"
  | "REJECTED"
  | "EXPIRED";

export interface TwoKeyPeerSignerIdentityDto {
  readonly entra_oid: string;
  readonly display_name: string;
  readonly upn_snapshot: string;
  readonly roles: readonly string[];
}

export interface DirectoryUserCandidateDto {
  readonly entra_tid: string;
  readonly entra_oid: string;
  readonly display_name: string;
  readonly upn: string;
  readonly mail: string | null;
  /** null = not checked: the directory permission in use cannot read the flag. */
  readonly account_enabled: boolean | null;
  readonly account_kind: DirectoryAccountKindCode;
  readonly onboarding_state?: WorkbenchUserOnboardingStateCode;
  readonly active_roles?: readonly SystemRoleCode[];
}

export interface TenantUserRoleBindingDto {
  readonly tenant_id: string;
  readonly entra_oid: string;
  readonly display_name: string;
  readonly upn: string;
  readonly role_code: SystemRoleCode;
  readonly binding_status: "ACTIVE" | "REVOKED" | string;
  readonly grant_origin: string;
  readonly is_external_guest: boolean;
  readonly guest_confirmed_by_oid: string | null;
  readonly granted_by_oid: string;
  readonly countersigned_by_oid: string | null;
  readonly proposal_id: string | null;
  readonly grant_worm_event_id: string | null;
  readonly revoke_worm_event_id: string | null;
  readonly revoked_by_oid: string | null;
  readonly revoke_reason: string | null;
  readonly granted_at_utc: string;
  readonly revoked_at_utc: string | null;
}

export interface TenantUserAccessProposalDto {
  readonly proposal_id: string;
  readonly tenant_id: string;
  readonly target_entra_oid: string;
  readonly target_display_name: string;
  readonly target_upn: string;
  readonly is_external_guest: boolean;
  readonly guest_confirmed: boolean;
  readonly requested_role_code: SystemRoleCode;
  readonly justification: string;
  readonly proposer_entra_oid: string;
  readonly proposer_display_name: string;
  readonly proposer_auth_age_seconds: number;
  readonly countersigner_entra_oid: string | null;
  readonly countersigner_display_name: string | null;
  readonly countersigner_auth_age_seconds: number | null;
  readonly proposal_status: UserAccessProposalStatusCode | string;
  readonly propose_worm_event_id: string | null;
  readonly ratify_worm_event_id: string | null;
  readonly reject_reason: string | null;
  readonly created_at_utc: string;
  readonly expires_at_utc: string;
  readonly decided_at_utc: string | null;
}

export interface TenantAccessRosterOverviewDto {
  readonly bindings: readonly TenantUserRoleBindingDto[];
  readonly proposals: readonly TenantUserAccessProposalDto[];
  readonly active_steward_count: number;
  readonly active_safety_approver_count: number;
  readonly active_finops_admin_count: number;
  readonly healthy_two_key_continuity: boolean;
  readonly peer_signers: readonly TwoKeyPeerSignerIdentityDto[];
}

export interface AvailableVerticalPackDescriptorDto {
  readonly pack_code: string;
  readonly pack_version: string;
  readonly vertical_slug?: string;
  readonly pack_semver?: string;
  readonly display_name?: string;
  readonly title?: string;
  readonly jcs_sha256?: string;
  readonly source_layer?: "CONTAINER_BASE" | "TENANT_WORM_RELEASE" | string;
}

export interface CandidatePackDiffSummaryDto {
  readonly draft_id?: string | null;
  readonly vertical_slug: string;
  readonly base_pack_semver?: string;
  readonly target_pack_semver?: string;
  readonly current_pack_semver?: string;
  readonly candidate_pack_semver?: string;
  readonly current_pack_jcs_sha256?: string;
  readonly candidate_pack_jcs_sha256?: string;
  readonly added_flange_count?: number;
  readonly added_pt_curve_count?: number;
  readonly added_fluid_count?: number;
  readonly added_material_or_corrosion_count?: number;
  readonly added_synonym_count: number;
  readonly has_safety_relaxation_warning?: boolean;
  readonly dual_human_platform_ratified?: boolean;
  readonly chiral_signing_key_id: string;
}

export type NormativePackDraftStatusCode =
  | "DRAFT_PENDING_PROOF"
  | "PROVEN_READY_FOR_PEER"
  | "SEALED_PROMOTED"
  | "REJECTED";

export interface NormativeFlangeDrillingDeltaRowDto {
  readonly standard_code: string;
  readonly nominal_label: string;
  readonly nominal_dn: number;
  readonly rating_class: string;
  readonly facing: string;
  readonly flange_od_mm: string;
  readonly pcd_mm: string;
  readonly bolt_count: number;
  readonly bolt_hole_dia_mm: string;
  readonly flange_thickness_mm: string;
  readonly bibliographic_citation: string;
}

export interface NormativePtCurveKnotDto {
  readonly temp_c: string;
  readonly max_pressure_bar: string;
}

export interface NormativePtCurveDeltaRowDto {
  readonly standard_code: string;
  readonly rating_class: string;
  readonly material_group: string;
  readonly min_hydrotest_divisor: string;
  readonly knots: readonly NormativePtCurveKnotDto[];
  readonly bibliographic_citation: string;
}

export interface NormativeFluidProfileDeltaRowDto {
  readonly fluid_key: string;
  readonly epistemic_regime: "F1_PURE_KNOWN" | "F2_CONCENTRATION_BOX" | "F3_OPEN_HUMILITY" | string;
  readonly aliases: readonly string[];
  readonly min_sg: string;
  readonly allows_ambient_default: boolean;
  readonly bibliographic_citation: string;
}

export interface NormativeIsocorrosionBandDeltaDto {
  readonly species_id: string;
  readonly max_conc_pct: string;
  readonly max_temp_c: string;
  readonly verdict: "COMPATIBLE_PASS" | "GUARDED_AMBER" | "INCOMPATIBLE_VETO" | string;
}

export interface NormativeMaterialDeltaRowDto {
  readonly material_id: string;
  readonly structural_class: string;
  readonly min_temp_c: string;
  readonly max_temp_c: string;
  readonly max_pressure_bar: string;
  readonly isocorrosion_bands: readonly NormativeIsocorrosionBandDeltaDto[];
  readonly bibliographic_citation: string;
}

export interface NormativeSymbolicProofReceiptDto {
  readonly passed: boolean;
  readonly violation_codes: readonly string[];
  readonly violation_details: readonly string[];
  readonly has_safety_relaxation_warning: boolean;
  readonly relaxation_warnings: readonly string[];
  readonly added_flange_count: number;
  readonly added_pt_curve_count: number;
  readonly added_fluid_count: number;
  readonly added_material_or_corrosion_count: number;
}

export interface NormativePackDraftDto {
  readonly draft_id: string;
  readonly tenant_id: string;
  readonly vertical_slug: string;
  readonly base_pack_semver: string;
  readonly target_pack_semver: string;
  readonly draft_status: NormativePackDraftStatusCode | string;
  readonly flange_drillings_delta: readonly NormativeFlangeDrillingDeltaRowDto[];
  readonly pt_curves_delta: readonly NormativePtCurveDeltaRowDto[];
  readonly fluid_profiles_delta: readonly NormativeFluidProfileDeltaRowDto[];
  readonly materials_and_corrosion_delta: {
    readonly materials?: readonly NormativeMaterialDeltaRowDto[];
  };
  readonly bibliographic_citation: string;
  readonly source_anchor_sha256: string | null;
  readonly source_bbox_json: {
    readonly page_number?: number;
    readonly x0_bps?: number;
    readonly y0_bps?: number;
    readonly x1_bps?: number;
    readonly y1_bps?: number;
  } | null;
  readonly symbolic_proof_receipt: NormativeSymbolicProofReceiptDto | null;
  readonly has_safety_relaxation_warning: boolean;
  readonly safety_relaxation_justification: string | null;
  readonly proposer_entra_oid: string;
  readonly proposer_display_name: string;
  readonly proposer_auth_age_seconds: number;
  readonly created_at_utc: string;
  readonly updated_at_utc: string;
}

export interface NormativeReferenceSheetImportResultDto {
  readonly source_anchor_sha256: string;
  readonly page_number: number;
  readonly bbox_bps: {
    readonly x0_bps: number;
    readonly y0_bps: number;
    readonly x1_bps: number;
    readonly y1_bps: number;
  };
  readonly proposed_flanges: readonly NormativeFlangeDrillingDeltaRowDto[];
  readonly proposed_pt_curves: readonly NormativePtCurveDeltaRowDto[];
  readonly proposed_fluids: readonly NormativeFluidProfileDeltaRowDto[];
  readonly proposed_materials: readonly NormativeMaterialDeltaRowDto[];
  readonly bibliographic_citation_hint: string;
}







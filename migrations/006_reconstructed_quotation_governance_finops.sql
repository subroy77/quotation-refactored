-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: quotation governance and FinOps. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- AREA E_demand_governance_finops: demand governance (kill switch, UAT airlock, calibration,
-- DEV_55 overlays, proposal issuance) and FinOps (rate cards, usage ledger, envelopes, leases,
-- model slot bindings). Reconstructed from the SQL in the code; idempotent.

-- ---------------------------------------------------------------------------
-- Area-local WORM trigger function (append-only tables reject UPDATE/DELETE).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_e_area_forbid_worm_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    RAISE EXCEPTION 'WORM_APPEND_ONLY_VIOLATION: % on %.% is forbidden',
        TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

-- ---------------------------------------------------------------------------
-- finops_rate_cards (global, not tenant scoped; read via role_scoped_read_tx)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_finops_ledger_adapter.py:152
CREATE TABLE IF NOT EXISTS public.finops_rate_cards (
    rate_card_id                        text PRIMARY KEY,
    provider                            text NOT NULL,
    model_or_sku                        text NOT NULL,
    price_per_1k_pages_micro_usd        bigint NOT NULL DEFAULT 0,
    price_per_1m_in_uncached_micro_usd  bigint NOT NULL DEFAULT 0,
    price_per_1m_in_cached_micro_usd    bigint NOT NULL DEFAULT 0,
    price_per_1m_out_micro_usd          bigint NOT NULL DEFAULT 0,
    usd_to_inr_bps                      bigint NOT NULL,
    CONSTRAINT ck_finops_rate_cards_provider
        CHECK (provider IN ('AZURE_DI', 'AZURE_OPENAI', 'AZURE_FOUNDRY_CROSS_VENDOR', 'LOCAL_OFFLINE')),
    CONSTRAINT ck_finops_rate_cards_non_negative
        CHECK (price_per_1k_pages_micro_usd >= 0
               AND price_per_1m_in_uncached_micro_usd >= 0
               AND price_per_1m_in_cached_micro_usd >= 0
               AND price_per_1m_out_micro_usd >= 0
               AND usd_to_inr_bps > 0)
);

-- Seed rows: exactly CANONICAL_DAY1_RATE_CARDS in pg_finops_ledger_adapter.py:32-123
-- (every rate_card_id referenced by foundry_model_router_adapter.py canonical bindings is here).
INSERT INTO public.finops_rate_cards (
    rate_card_id, provider, model_or_sku,
    price_per_1k_pages_micro_usd, price_per_1m_in_uncached_micro_usd,
    price_per_1m_in_cached_micro_usd, price_per_1m_out_micro_usd, usd_to_inr_bps
) VALUES
    ('azure-di:prebuilt-layout:2024-11-30:v1', 'AZURE_DI', 'prebuilt-layout-s0', 10000000, 0, 0, 0, 865000),
    ('azure-openai:gpt-4.1:2025-04-14:v1', 'AZURE_OPENAI', 'gpt-4.1', 0, 2000000, 500000, 8000000, 865000),
    ('azure-openai:gpt-4.1-mini:2025-04-14:v1', 'AZURE_OPENAI', 'gpt-4.1-mini', 0, 400000, 100000, 1600000, 865000),
    ('azure-openai:o4-mini:2025-04-16:v1', 'AZURE_OPENAI', 'o4-mini', 0, 1100000, 275000, 4400000, 865000),
    ('azure-openai:gpt-4o:2024-11-20:v1', 'AZURE_OPENAI', 'gpt-4o-2024-11-20', 0, 2500000, 1250000, 10000000, 865000),
    ('azure-openai:o3-mini:2025-01-31:v1', 'AZURE_OPENAI', 'o3-mini', 0, 1100000, 550000, 4400000, 865000),
    ('azure-foundry:cross-vendor-critic:v1', 'AZURE_FOUNDRY_CROSS_VENDOR', 'foundry-multimodal-critic', 0, 3000000, 750000, 12000000, 865000),
    ('azure-openai:text-embedding-3-large:v1', 'AZURE_OPENAI', 'text-embedding-3-large', 0, 130000, 0, 0, 865000),
    ('local-offline:zero-cost:v1', 'LOCAL_OFFLINE', 'deterministic-cpu-zero-cost', 0, 0, 0, 0, 865000)
ON CONFLICT (rate_card_id) DO NOTHING;

-- ---------------------------------------------------------------------------
-- finops_usage_ledger (append-only, rollback-proof spend ledger)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_finops_ledger_adapter.py:189
CREATE TABLE IF NOT EXISTS public.finops_usage_ledger (
    usage_event_id          uuid PRIMARY KEY,
    tenant_id               uuid NOT NULL,
    idempotency_call_key    text NOT NULL,
    recorded_at             timestamptz NOT NULL DEFAULT now(),
    economic_plane          text NOT NULL,
    lifecycle_cohort        text NOT NULL,
    operation_stage         text NOT NULL,
    cache_disposition       text NOT NULL,
    w3c_trace_id            text NOT NULL,
    w3c_span_id             text NOT NULL,
    supply_batch_id         uuid,
    supply_job_id           uuid,
    supply_artifact_id      uuid,
    demand_rfq_id           uuid,
    demand_quote_ver_id     uuid,
    rate_card_id            text NOT NULL,
    attempt_seq             integer NOT NULL DEFAULT 1,
    http_status_code        integer NOT NULL,
    latency_ms              integer NOT NULL,
    ocr_pages_count         integer NOT NULL DEFAULT 0,
    input_tokens_uncached   bigint NOT NULL DEFAULT 0,
    input_tokens_cached     bigint NOT NULL DEFAULT 0,
    output_tokens           bigint NOT NULL DEFAULT 0,
    billed_cost_micro_usd   bigint NOT NULL DEFAULT 0,
    billed_cost_micro_inr   bigint NOT NULL DEFAULT 0,
    avoided_cost_micro_inr  bigint NOT NULL DEFAULT 0,
    CONSTRAINT uq_finops_usage_ledger_tenant_idempotency UNIQUE (tenant_id, idempotency_call_key),
    CONSTRAINT ck_finops_usage_ledger_economic_plane
        CHECK (economic_plane IN ('SUPPLY_SIDE', 'DEMAND_SIDE', 'GOVERNANCE_AUDIT')),
    CONSTRAINT ck_finops_usage_ledger_lifecycle_cohort
        CHECK (lifecycle_cohort IN ('SUPPLY_COLD_START_SEED', 'SUPPLY_MONTHLY_DELTA',
                                    'SUPPLY_REEXTRACT_UPGRADE', 'DEMAND_LIVE_QUOTE',
                                    'DEMAND_SHADOW_CANARY')),
    CONSTRAINT ck_finops_usage_ledger_cache_disposition
        CHECK (cache_disposition IN ('BILLED_CLOUD_CALL', 'CACHE_HIT_AVOIDED'))
);
CREATE INDEX IF NOT EXISTS ix_finops_usage_ledger_tenant_recorded
    ON public.finops_usage_ledger (tenant_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS ix_finops_usage_ledger_tenant_rfq
    ON public.finops_usage_ledger (tenant_id, demand_rfq_id) WHERE demand_rfq_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_finops_usage_ledger_tenant_artifact
    ON public.finops_usage_ledger (tenant_id, supply_artifact_id) WHERE supply_artifact_id IS NOT NULL;

DROP TRIGGER IF EXISTS trg_finops_usage_ledger_worm ON public.finops_usage_ledger;
CREATE TRIGGER trg_finops_usage_ledger_worm
    BEFORE UPDATE OR DELETE ON public.finops_usage_ledger
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- supply_model_slot_bindings (tenant model deployment slots)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/catalog_guild/foundry_model_router_adapter.py:359
CREATE TABLE IF NOT EXISTS public.supply_model_slot_bindings (
    binding_id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                   uuid NOT NULL,
    plane_quota_pool            text NOT NULL,
    logical_slot_code           text NOT NULL,
    provider_vendor             text NOT NULL,
    azure_region                text NOT NULL,
    azure_geography             text NOT NULL,
    deployment_sku              text NOT NULL,
    deployment_name             text NOT NULL,
    model_family_lineage        text NOT NULL,
    pinned_model_version        text NOT NULL,
    tpm_quota_limit             bigint NOT NULL,
    rate_card_id                text NOT NULL,
    embedding_dimensions        integer,
    zdr_abuse_opt_out_enabled   boolean NOT NULL DEFAULT false,
    is_active                   boolean NOT NULL DEFAULT true,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_supply_model_slot_bindings_plane_quota_pool
        CHECK (plane_quota_pool IN ('SUPPLY_BATCH_25PCT_POOL', 'DEMAND_LIVE_75PCT_POOL'))
);
CREATE INDEX IF NOT EXISTS ix_supply_model_slot_bindings_tenant_active
    ON public.supply_model_slot_bindings (tenant_id, plane_quota_pool, logical_slot_code)
    WHERE is_active;

-- ---------------------------------------------------------------------------
-- demand_finops_envelopes (one row per tenant)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:768
CREATE TABLE IF NOT EXISTS public.demand_finops_envelopes (
    tenant_id                                   uuid PRIMARY KEY,
    monthly_demand_ceiling_micro_inr            bigint NOT NULL,
    daily_demand_soft_cap_micro_inr             bigint NOT NULL,
    per_quote_hard_cap_micro_inr                bigint NOT NULL,
    shadow_canary_monthly_cap_micro_inr         bigint NOT NULL,
    tranche_lease_ttl_seconds                   integer NOT NULL,
    engineer_assist_attention_value_micro_inr   bigint NOT NULL,
    notary_key_id                               text NOT NULL,
    notary_key_role_scope                       text NOT NULL,
    notary_ed25519_sig_hex                      text NOT NULL,
    worm_event_id                               uuid,
    updated_by_oid                              uuid NOT NULL,
    updated_by_display                          text NOT NULL,
    update_reason                               text NOT NULL,
    updated_at_utc                              timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- demand_finops_tranche_leases (30s pre-call reservations)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:621
CREATE TABLE IF NOT EXISTS public.demand_finops_tranche_leases (
    lease_id                    uuid PRIMARY KEY,
    tenant_id                   uuid NOT NULL,
    quote_case_uuid             uuid NOT NULL,
    revision_label              text NOT NULL,
    logical_slot_code           text NOT NULL,
    lifecycle_cohort            text NOT NULL,
    estimated_cost_micro_inr    bigint NOT NULL,
    lease_status                text NOT NULL DEFAULT 'ACTIVE_LEASED',
    leased_at_utc               timestamptz NOT NULL DEFAULT now(),
    lease_expires_at_utc        timestamptz NOT NULL,
    resolved_at_utc             timestamptz,
    settled_usage_event_id      uuid,
    CONSTRAINT ck_demand_finops_tranche_leases_status
        CHECK (lease_status IN ('ACTIVE_LEASED', 'SETTLED', 'RELEASED', 'EXPIRED_RECLAIMED'))
);
CREATE INDEX IF NOT EXISTS ix_demand_finops_tranche_leases_tenant_active
    ON public.demand_finops_tranche_leases (tenant_id, lease_expires_at_utc)
    WHERE lease_status = 'ACTIVE_LEASED';

-- ---------------------------------------------------------------------------
-- demand_autonomy_kill_switches (one row per tenant)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:1043
CREATE TABLE IF NOT EXISTS public.demand_autonomy_kill_switches (
    tenant_id                       uuid PRIMARY KEY,
    configured_autonomy_tier        text NOT NULL,
    nursery_rollout_stage           text NOT NULL,
    emergency_kill_switch_engaged   boolean NOT NULL DEFAULT false,
    kill_switch_reason              text NOT NULL,
    qos_p0_weight_bps               integer NOT NULL,
    qos_p1_weight_bps               integer NOT NULL,
    qos_p2_weight_bps               integer NOT NULL,
    aimd_max_demand_workers         integer NOT NULL,
    queue_depth_shed_p2_threshold   integer NOT NULL,
    last_audit_event_id             uuid,
    updated_by_oid                  uuid NOT NULL,
    updated_at_utc                  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_autonomy_kill_switches_tier
        CHECK (configured_autonomy_tier IN ('MANUAL_ONLY_T0', 'ASSISTED_DRAFT_T1', 'SUPERVISED_AUTOPILOT_T2')),
    CONSTRAINT ck_demand_autonomy_kill_switches_stage
        CHECK (nursery_rollout_stage IN ('SHADOW_OBSERVATION_ONLY', 'CANARY_ASSISTED_PILOT', 'GRADUATED_CO_PILOT'))
);

-- ---------------------------------------------------------------------------
-- demand_kill_switch_audit_events (WORM, Ed25519 hash chain)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:990
CREATE TABLE IF NOT EXISTS public.demand_kill_switch_audit_events (
    audit_event_id                  uuid PRIMARY KEY,
    tenant_id                       uuid NOT NULL,
    audit_seq                       bigint GENERATED BY DEFAULT AS IDENTITY,
    action_kind                     text NOT NULL,
    previous_autonomy_tier          text NOT NULL,
    new_autonomy_tier               text NOT NULL,
    previous_nursery_stage          text NOT NULL,
    new_nursery_stage               text NOT NULL,
    emergency_kill_switch_engaged   boolean NOT NULL,
    qos_snapshot_json               jsonb NOT NULL,
    reason_text                     text NOT NULL,
    actor_entra_oid                 uuid NOT NULL,
    actor_auth_mode                 text NOT NULL,
    actor_token_uti_sha256          text NOT NULL,
    actor_auth_age_seconds          integer NOT NULL,
    notary_key_id                   text NOT NULL,
    notary_key_role_scope           text NOT NULL,
    notary_ed25519_sig_hex          text NOT NULL,
    prev_chain_sha256               text NOT NULL,
    row_chain_sha256                text NOT NULL,
    recorded_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_demand_kill_switch_audit_events_seq UNIQUE (audit_seq),
    CONSTRAINT ck_demand_kill_switch_audit_events_action_kind
        CHECK (action_kind IN ('KILL_SWITCH_ENGAGED', 'KILL_SWITCH_RELEASED', 'AUTONOMY_TIER_CHANGED',
                               'NURSERY_STAGE_CHANGED', 'QOS_POLICY_UPDATED')),
    CONSTRAINT ck_demand_kill_switch_audit_events_tiers
        CHECK (previous_autonomy_tier IN ('MANUAL_ONLY_T0', 'ASSISTED_DRAFT_T1', 'SUPERVISED_AUTOPILOT_T2')
               AND new_autonomy_tier IN ('MANUAL_ONLY_T0', 'ASSISTED_DRAFT_T1', 'SUPERVISED_AUTOPILOT_T2')),
    CONSTRAINT ck_demand_kill_switch_audit_events_stages
        CHECK (previous_nursery_stage IN ('SHADOW_OBSERVATION_ONLY', 'CANARY_ASSISTED_PILOT', 'GRADUATED_CO_PILOT')
               AND new_nursery_stage IN ('SHADOW_OBSERVATION_ONLY', 'CANARY_ASSISTED_PILOT', 'GRADUATED_CO_PILOT')),
    CONSTRAINT ck_demand_kill_switch_audit_events_auth_mode
        CHECK (actor_auth_mode IN ('ENTRA_OIDC_V2', 'EPHEMERAL_OIDC_RS256'))
);
CREATE INDEX IF NOT EXISTS ix_demand_kill_switch_audit_events_tenant_seq
    ON public.demand_kill_switch_audit_events (tenant_id, audit_seq);

DROP TRIGGER IF EXISTS trg_demand_kill_switch_audit_events_worm ON public.demand_kill_switch_audit_events;
CREATE TRIGGER trg_demand_kill_switch_audit_events_worm
    BEFORE UPDATE OR DELETE ON public.demand_kill_switch_audit_events
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- demand_uat_evaluation_requests (queue; canary claims with FOR UPDATE SKIP LOCKED)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_demand_uat_airlock_repository.py:163
CREATE TABLE IF NOT EXISTS public.demand_uat_evaluation_requests (
    request_id                  uuid PRIMARY KEY,
    tenant_id                   uuid NOT NULL,
    run_scope                   text NOT NULL,
    cartridge_epoch_sha256      text NOT NULL,
    calibration_map_sha256      text NOT NULL,
    overlay_bundle_sha256       text NOT NULL,
    requested_by_entra_oid      uuid NOT NULL,
    requested_auth_mode         text NOT NULL,
    status                      text NOT NULL DEFAULT 'QUEUED_FOR_CANARY_JOB',
    azure_job_execution_name    text,
    worker_execution_id         text,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_uat_evaluation_requests_run_scope
        CHECK (run_scope IN ('DEV_55_DRY_RUN', 'RELEASE_GATE_BLIND_HOLDOUT')),
    CONSTRAINT ck_demand_uat_evaluation_requests_status
        CHECK (status IN ('QUEUED_FOR_CANARY_JOB', 'RUNNING_IN_AIRLOCK', 'COMPLETED_PASS',
                          'COMPLETED_GATE_BLOCKED', 'FAILED_AIRLOCK_ABORT'))
);
CREATE INDEX IF NOT EXISTS ix_demand_uat_evaluation_requests_claim
    ON public.demand_uat_evaluation_requests (tenant_id, created_at_utc)
    WHERE status IN ('QUEUED_FOR_CANARY_JOB', 'RUNNING_IN_AIRLOCK');
CREATE INDEX IF NOT EXISTS ix_demand_uat_evaluation_requests_tenant_created
    ON public.demand_uat_evaluation_requests (tenant_id, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- demand_uat_evaluation_runs (WORM aggregate scorecards; one per request)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_demand_uat_airlock_repository.py:362
CREATE TABLE IF NOT EXISTS public.demand_uat_evaluation_runs (
    uat_run_id                      uuid PRIMARY KEY,
    request_id                      uuid NOT NULL,
    tenant_id                       uuid NOT NULL,
    run_scope                       text NOT NULL,
    cartridge_epoch_sha256          text NOT NULL,
    calibration_map_sha256          text NOT NULL,
    overlay_bundle_sha256           text NOT NULL,
    dev55_case_count                integer NOT NULL,
    dev55_w_exact_bps               integer NOT NULL,
    dev55_w_cone_bps                integer NOT NULL,
    dev55_w_abstain_bps             integer NOT NULL,
    dev55_weighted_3warrant_bps     integer NOT NULL,
    holdout_case_count              integer NOT NULL,
    holdout_weighted_3warrant_bps   integer,
    delta_gen_bps                   integer NOT NULL,
    i_safe_passed                   boolean NOT NULL,
    i_prose_passed                  boolean NOT NULL,
    ppi_prose_lcb95_bps             integer NOT NULL,
    pass_k_rate_bps                 integer NOT NULL,
    calibration_ece_post_bps        integer NOT NULL,
    multiplicative_gate_passed      boolean NOT NULL,
    blocking_reason_codes           text[] NOT NULL DEFAULT '{}'::text[],
    dev55_scorecard_detail_blob_uri text,
    notary_key_id                   text NOT NULL,
    notary_key_role_scope           text NOT NULL,
    notary_ed25519_sig_hex          text NOT NULL,
    created_at_utc                  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_demand_uat_evaluation_runs_request UNIQUE (tenant_id, request_id),
    CONSTRAINT ck_demand_uat_evaluation_runs_run_scope
        CHECK (run_scope IN ('DEV_55_DRY_RUN', 'RELEASE_GATE_BLIND_HOLDOUT'))
);
CREATE INDEX IF NOT EXISTS ix_demand_uat_evaluation_runs_tenant_created
    ON public.demand_uat_evaluation_runs (tenant_id, created_at_utc DESC);

DROP TRIGGER IF EXISTS trg_demand_uat_evaluation_runs_worm ON public.demand_uat_evaluation_runs;
CREATE TRIGGER trg_demand_uat_evaluation_runs_worm
    BEFORE UPDATE OR DELETE ON public.demand_uat_evaluation_runs
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- demand_isotonic_calibration_maps (WORM signed PAVA maps)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_demand_calibration_repository.py:193
CREATE TABLE IF NOT EXISTS public.demand_isotonic_calibration_maps (
    calibration_map_id                  uuid PRIMARY KEY,
    tenant_id                           uuid NOT NULL,
    model_slot_name                     text NOT NULL,
    model_weight_epoch                  text NOT NULL,
    cohort_provenance_kind              text NOT NULL,
    ring0_thresholds_bps                integer[] NOT NULL,
    knots_jcs_json                      jsonb NOT NULL,
    sample_count                        integer NOT NULL,
    ece_pre_bps                         integer NOT NULL,
    ece_post_bps                        integer NOT NULL,
    brier_pre_bps                       integer NOT NULL,
    brier_post_bps                      integer NOT NULL,
    calibration_gate_passed             boolean NOT NULL,
    calibration_map_sha256              text NOT NULL,
    calibration_cohort_manifest_blob_uri text,
    notary_key_id                       text NOT NULL,
    notary_key_role_scope               text NOT NULL,
    notary_ed25519_sig_hex              text NOT NULL,
    created_at_utc                      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_isotonic_calibration_maps_thresholds
        CHECK (cardinality(ring0_thresholds_bps) = 3)
);
CREATE INDEX IF NOT EXISTS ix_demand_isotonic_calibration_maps_tenant_sha
    ON public.demand_isotonic_calibration_maps (tenant_id, calibration_map_sha256);
CREATE INDEX IF NOT EXISTS ix_demand_isotonic_calibration_maps_tenant_slot_epoch
    ON public.demand_isotonic_calibration_maps (tenant_id, model_slot_name, model_weight_epoch, created_at_utc DESC);

DROP TRIGGER IF EXISTS trg_demand_isotonic_calibration_maps_worm ON public.demand_isotonic_calibration_maps;
CREATE TRIGGER trg_demand_isotonic_calibration_maps_worm
    BEFORE UPDATE OR DELETE ON public.demand_isotonic_calibration_maps
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- demand_uat_safety_exception_overlays (WORM DEV_55 overlays, supersession chain)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_demand_uat_safety_overlay_repository.py:135
CREATE TABLE IF NOT EXISTS public.demand_uat_safety_exception_overlays (
    overlay_id                          uuid PRIMARY KEY,
    tenant_id                           uuid NOT NULL,
    eval_partition                      text NOT NULL,
    case_id                             text NOT NULL,
    item_tag_or_slot_key                text NOT NULL,
    exception_class                     text NOT NULL,
    historical_offer_defect_summary     text NOT NULL,
    expected_safe_system_verdict        text NOT NULL,
    buyer_clause_evidence_sha256        text NOT NULL,
    buyer_clause_evidence_blob_uri      text,
    adjudication_status                 text NOT NULL,
    supersedes_overlay_id               uuid,
    proposer_entra_oid                  uuid NOT NULL,
    proposer_auth_mode                  text NOT NULL,
    proposer_token_uti_sha256           text NOT NULL,
    proposer_auth_age_seconds           integer NOT NULL,
    approver_entra_oid                  uuid NOT NULL,
    approver_auth_mode                  text NOT NULL,
    approver_token_uti_sha256           text NOT NULL,
    approver_auth_age_seconds           integer NOT NULL,
    notary_key_id                       text NOT NULL,
    notary_key_role_scope               text NOT NULL,
    notary_ed25519_sig_hex              text NOT NULL,
    created_at_utc                      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_uat_safety_exception_overlays_partition
        CHECK (eval_partition = 'DEV_55'),
    CONSTRAINT ck_demand_uat_safety_exception_overlays_class
        CHECK (exception_class IN ('SILENT_EX_DOWNGRADE_VETO', 'LAWFUL_IS_BARRIER_WP_EXEMPTION',
                                   'FLUID_PHASE_MISMATCH_VETO', 'NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS',
                                   'CROSS_SHEET_SG_OR_TAG_DROP', 'SILENT_TEMP_OR_RANGE_DERATING',
                                   'SILENT_WETTED_MOC_SUBSTITUTION', 'QUANTITY_OR_SIZE_COLLAPSE',
                                   'LEGAL_KYC_TAX_OR_WARRANTY_DRIFT', 'TOXIC_CORRUPT_DATASHEET_ANOMALY')),
    CONSTRAINT ck_demand_uat_safety_exception_overlays_status
        CHECK (adjudication_status IN ('RATIFIED_ACTIVE', 'SUPERSEDED', 'REVOKED')),
    CONSTRAINT ck_demand_uat_safety_exception_overlays_no_self_supersede
        CHECK (supersedes_overlay_id IS NULL OR supersedes_overlay_id <> overlay_id)
);
-- 23505 here is mapped to DUPLICATE_SUPERSEDES_ACTIVE_TIP_CONFLICT (overlay repository :198).
CREATE UNIQUE INDEX IF NOT EXISTS uq_demand_uat_safety_exception_overlays_supersedes
    ON public.demand_uat_safety_exception_overlays (tenant_id, supersedes_overlay_id)
    WHERE supersedes_overlay_id IS NOT NULL;

DROP TRIGGER IF EXISTS trg_demand_uat_safety_exception_overlays_worm ON public.demand_uat_safety_exception_overlays;
CREATE TRIGGER trg_demand_uat_safety_exception_overlays_worm
    BEFORE UPDATE OR DELETE ON public.demand_uat_safety_exception_overlays
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- demand_dev55_overlay_proposals (2-touch proposals; mutable status)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_demand_uat_safety_overlay_repository.py:311
CREATE TABLE IF NOT EXISTS public.demand_dev55_overlay_proposals (
    proposal_id                         uuid PRIMARY KEY,
    tenant_id                           uuid NOT NULL,
    overlay_key                         text NOT NULL,
    target_case_id                      text NOT NULL,
    proposal_payload_json               jsonb NOT NULL DEFAULT '{}'::jsonb,
    premise_state_sha256                text NOT NULL,
    proposer_entra_oid                  uuid NOT NULL,
    proposer_token_uti_sha256           text NOT NULL,
    proposer_auth_age_seconds           integer NOT NULL,
    countersigner_entra_oid             uuid,
    countersigner_token_uti_sha256      text,
    countersigner_auth_age_seconds      integer,
    proposal_status                     text NOT NULL DEFAULT 'PENDING_COUNTERSIGN',
    rejection_reason                    text,
    expires_at_utc                      timestamptz NOT NULL,
    ratified_at_utc                     timestamptz,
    created_at_utc                      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_dev55_overlay_proposals_status
        CHECK (proposal_status IN ('PENDING_COUNTERSIGN', 'RATIFIED', 'REJECTED', 'EXPIRED'))
);
CREATE INDEX IF NOT EXISTS ix_demand_dev55_overlay_proposals_tenant_status
    ON public.demand_dev55_overlay_proposals (tenant_id, proposal_status, created_at_utc);

-- ---------------------------------------------------------------------------
-- demand_rendered_proposals (release-gate-verified renders; upsert on idempotency key)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/pg_proposal_issuance_repository.py:180
CREATE TABLE IF NOT EXISTS public.demand_rendered_proposals (
    render_id                   uuid PRIMARY KEY,
    tenant_id                   uuid NOT NULL,
    quote_case_uuid             uuid NOT NULL,
    snapshot_id                 uuid NOT NULL,
    revision_label              text NOT NULL,
    quote_reference_no          text NOT NULL,
    envelope_mode               text NOT NULL,
    channel_binding_code        text NOT NULL,
    template_pack_sha256        text NOT NULL,
    render_status               text NOT NULL,
    docx_worm_blob_uri          text,
    docx_sha256                 text,
    pdf_worm_blob_uri           text,
    pdf_sha256                  text,
    xlsx_worm_blob_uri          text,
    xlsx_sha256                 text,
    qap_annexure_worm_uri       text,
    regret_schedule_worm_uri    text,
    check_c8_verified           boolean NOT NULL DEFAULT false,
    wall1_zero_price_verified   boolean NOT NULL DEFAULT false,
    release_gate_report_sha256  text NOT NULL,
    release_gate_summary_json   jsonb NOT NULL DEFAULT '{}'::jsonb,
    worm_retain_until_utc       timestamptz,
    idempotency_key             text NOT NULL,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_demand_rendered_proposals_tenant_idempotency UNIQUE (tenant_id, idempotency_key),
    CONSTRAINT ck_demand_rendered_proposals_envelope_mode
        CHECK (envelope_mode IN ('TECHNICAL_ONLY_UNPRICED', 'TECHNICAL_AND_COMMERCIAL_SEPARATE'))
);
CREATE INDEX IF NOT EXISTS ix_demand_rendered_proposals_case_revision
    ON public.demand_rendered_proposals (tenant_id, quote_case_uuid, revision_label, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- demand_portal_turnaround_fills (WORM turnaround receipts)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/pg_proposal_issuance_repository.py:312
CREATE TABLE IF NOT EXISTS public.demand_portal_turnaround_fills (
    turnaround_fill_id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                       uuid NOT NULL,
    render_id                       uuid NOT NULL,
    source_artifact_id              uuid NOT NULL,
    format_kind                     text NOT NULL,
    source_sanitized_blob_uri       text NOT NULL,
    redacted_projection_blob_uri    text,
    output_worm_blob_uri            text NOT NULL,
    output_sha256                   text NOT NULL,
    filled_cells_count              integer NOT NULL DEFAULT 0,
    preserved_formula_cells_count   integer NOT NULL DEFAULT 0,
    owasp_escaped_cells_count       integer NOT NULL DEFAULT 0,
    hidden_sheets_verified_intact   boolean NOT NULL,
    wall1_zero_price_verified       boolean NOT NULL,
    companion_notice_code           text,
    cell_audit_log_json             jsonb NOT NULL DEFAULT '[]'::jsonb,
    cell_audit_overflow_blob_uri    text,
    created_at_utc                  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_demand_portal_turnaround_fills_format_kind
        CHECK (format_kind IN ('STRUCTURED_WORKBOOK_META_PRESERVING', 'LEGACY_BIFF8_COMPANION_WORKBOOK',
                               'DELIMITED_SCHEDULE_CSV', 'MULTI_ROUND_DEVIATION_WORKBOOK')),
    CONSTRAINT ck_demand_portal_turnaround_fills_verified
        CHECK (hidden_sheets_verified_intact AND wall1_zero_price_verified)
);
CREATE INDEX IF NOT EXISTS ix_demand_portal_turnaround_fills_tenant_render
    ON public.demand_portal_turnaround_fills (tenant_id, render_id, created_at_utc);

DROP TRIGGER IF EXISTS trg_demand_portal_turnaround_fills_worm ON public.demand_portal_turnaround_fills;
CREATE TRIGGER trg_demand_portal_turnaround_fills_worm
    BEFORE UPDATE OR DELETE ON public.demand_portal_turnaround_fills
    FOR EACH ROW EXECUTE FUNCTION public.trg_e_area_forbid_worm_mutation();


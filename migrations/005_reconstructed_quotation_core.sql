-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: quotation core. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- Area D: demand quote core (cases, revisions, artifacts, jobs, outbox, WORM, compliance, pins).
-- Reconstructed from the SQL the code runs. Idempotent.

-- ---------------------------------------------------------------------------------------------
-- Cases and revisions
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_quote_case_repository.py:591, postgres_demand_intake_and_projection_adapter.py:4235
CREATE TABLE IF NOT EXISTS public.demand_quote_cases (
    tenant_id                   uuid        NOT NULL,
    quote_case_uuid             uuid        NOT NULL,
    external_case_ref           text        NOT NULL,
    enquiry_title               text        NOT NULL DEFAULT '',
    customer_name_display       text        NOT NULL DEFAULT '',
    eval_split_partition        text        NOT NULL DEFAULT 'LIVE_PRODUCTION',
    case_status                 text        NOT NULL DEFAULT 'ACTIVE_OPEN',
    case_intake_source          text,
    latest_revision_label       text        NOT NULL DEFAULT 'R0',
    created_by_entra_oid        uuid        NOT NULL,
    first_mail_received_at_utc  timestamptz,
    assigned_engineer_oid       uuid,
    assigned_at_utc             timestamptz,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_quote_cases PRIMARY KEY (tenant_id, quote_case_uuid),
    CONSTRAINT chk_demand_quote_cases_eval_split_partition CHECK (
        eval_split_partition IN ('LIVE_PRODUCTION', 'DEV_55', 'BLIND_HOLDOUT_30', 'UNPAIRED_ARCHIVE_15'))
);
CREATE INDEX IF NOT EXISTS ix_demand_quote_cases_external_ref
    ON public.demand_quote_cases (tenant_id, external_case_ref);
CREATE INDEX IF NOT EXISTS ix_demand_quote_cases_updated
    ON public.demand_quote_cases (tenant_id, updated_at_utc DESC, quote_case_uuid DESC);

-- evidence: postgres_quote_case_repository.py:611, postgres_demand_intake_and_projection_adapter.py:4259
CREATE TABLE IF NOT EXISTS public.demand_quote_revisions (
    tenant_id                   uuid        NOT NULL,
    quote_case_uuid             uuid        NOT NULL,
    revision_label              text        NOT NULL,
    parent_revision_label       text,
    trigger_regime              text        NOT NULL DEFAULT 'INITIAL_INTAKE',
    lifecycle_stage             text        NOT NULL DEFAULT 'S1_ENQUIRY_INGESTED',
    turn_exec_status            text        NOT NULL DEFAULT 'QUEUED',
    pace_mode                   text        NOT NULL DEFAULT 'GUIDED_COPILOT',
    commercial_scope_mode       text        NOT NULL DEFAULT 'TECHNICAL_ONLY_V1_WALL1_LOCKED',
    v_intake                    integer     NOT NULL DEFAULT 0,
    v_compliance                integer     NOT NULL DEFAULT 0,
    v_bom                       integer     NOT NULL DEFAULT 0,
    v_sourcing                  integer     NOT NULL DEFAULT 0,
    v_pricing                   integer     NOT NULL DEFAULT 0,
    v_terms                     integer     NOT NULL DEFAULT 0,
    v_proposal                  integer     NOT NULL DEFAULT 0,
    turn_seq                    bigint      NOT NULL DEFAULT 0,
    preemption_epoch            integer     NOT NULL DEFAULT 1,
    pinned_epoch_sha256         text,
    pinned_activation_seq       bigint,
    pinned_epoch_is_revoked     boolean     NOT NULL DEFAULT false,
    pinned_five_leaf_json       jsonb       NOT NULL DEFAULT '{}'::jsonb,
    valid_until_date            date,
    market_channel_lens_code    text,
    buyer_account_id            uuid,
    consultant_profile_id       uuid,
    source_sandbox_draft_id     uuid,
    committed_wal_lsn           pg_lsn,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_quote_revisions PRIMARY KEY (tenant_id, quote_case_uuid, revision_label)
);
CREATE INDEX IF NOT EXISTS ix_demand_quote_revisions_buyer
    ON public.demand_quote_revisions (tenant_id, buyer_account_id);

-- ---------------------------------------------------------------------------------------------
-- Turn commit products (written by public.commit_verified_copilot_turn / commit_verified_quote_turn, area G)
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_quote_case_repository.py:777, postgres_sanitized_state_handle_adapter.py:258
CREATE TABLE IF NOT EXISTS public.demand_quote_turn_events (
    turn_event_id                 uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                     uuid        NOT NULL,
    quote_case_uuid               uuid        NOT NULL,
    revision_label                text        NOT NULL,
    turn_seq                      bigint      NOT NULL,
    turn_exec_status              text,
    prose_gate_status             text,
    is_frozen_issuance            boolean     NOT NULL DEFAULT false,
    mutated_spec_group_ids        text[]      NOT NULL DEFAULT '{}'::text[],
    inline_glassbox_json          jsonb,
    overflow_claim_blob_uri       text,
    overflow_claim_sha256         text,
    sub_aggregate_digest_sha256   text,
    saga_generation               integer     NOT NULL DEFAULT 1,
    idempotency_key               text,
    event_archive_blob_uri        text,
    event_archive_sha256          text,
    last_processed_signal_seq     bigint,
    sanitized_projection_blob_uri text,
    sanitized_projection_sha256   text,
    created_at_utc                timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_quote_turn_events PRIMARY KEY (turn_event_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_quote_turn_events_turn
    ON public.demand_quote_turn_events (tenant_id, quote_case_uuid, revision_label, turn_seq DESC);
CREATE INDEX IF NOT EXISTS ix_demand_quote_turn_events_idem
    ON public.demand_quote_turn_events (tenant_id, quote_case_uuid, revision_label, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

-- evidence: postgres_quote_case_repository.py:758, pg_worm_notary_adapter.py:975, transactional_quote_repo.py:211
CREATE TABLE IF NOT EXISTS public.demand_quote_worm_ledger (
    ledger_seq               bigint      GENERATED BY DEFAULT AS IDENTITY,
    tenant_id                uuid        NOT NULL,
    quote_case_uuid          uuid        NOT NULL,
    revision_label           text        NOT NULL,
    entry_kind               text        NOT NULL,
    turn_seq                 bigint,
    prev_row_chain_sha256    text,
    turn_payload_sha256      text,
    row_chain_sha256         text        NOT NULL,
    proposer_auth_mode       text,
    notary_key_id            text,
    notary_ed25519_sig_hex   text,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_quote_worm_ledger PRIMARY KEY (ledger_seq)
);
CREATE INDEX IF NOT EXISTS ix_demand_quote_worm_ledger_tip
    ON public.demand_quote_worm_ledger (tenant_id, quote_case_uuid, revision_label, ledger_seq DESC);

-- evidence: postgres_quote_case_repository.py:1197, pg_worm_notary_adapter.py:865, pg_platform_ops_and_daemon_repository.py:1366
CREATE TABLE IF NOT EXISTS public.demand_frozen_quote_snapshots (
    snapshot_id                           uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                             uuid        NOT NULL,
    quote_case_uuid                       uuid        NOT NULL,
    revision_label                        text        NOT NULL,
    turn_seq                              bigint      NOT NULL,
    kernel_git_sha                        text        NOT NULL,
    cartridge_merkle_root                 text        NOT NULL,
    demand_evidence_merkle_root           text        NOT NULL,
    lifted_symbolic_envelope_merkle_root  text        NOT NULL,
    calibration_map_sha256                text        NOT NULL,
    v_live_sealed                         integer[]   NOT NULL,
    compliance_and_scope_envelope_sha256  text        NOT NULL,
    authority_grant_chain_sha256          text        NOT NULL,
    prev_worm_chain_sha256                text        NOT NULL,
    kleppmann_fencing_token               bigint      NOT NULL,
    reproducibility_vector_sha256         text        NOT NULL,
    snapshot_sha256                       text        NOT NULL,
    worm_chain_sha256                     text        NOT NULL,
    notary_key_id                         text        NOT NULL,
    notary_key_role_scope                 text,
    notary_ed25519_sig_hex                text        NOT NULL,
    pinned_activation_seq                 bigint      NOT NULL,
    lifted_envelope_claim_blob_uri        text,
    validity_expires_at_utc               timestamptz,
    committed_wal_lsn                     pg_lsn      NOT NULL DEFAULT pg_current_wal_lsn(),
    issued_at_utc                         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_frozen_quote_snapshots PRIMARY KEY (snapshot_id),
    CONSTRAINT uq_demand_frozen_quote_snapshots_revision UNIQUE (tenant_id, quote_case_uuid, revision_label)
);
CREATE INDEX IF NOT EXISTS ix_demand_frozen_quote_snapshots_issued
    ON public.demand_frozen_quote_snapshots (tenant_id, issued_at_utc DESC);

-- evidence: rfq_turn_persistence_adapter.py:144, transactional_quote_repo.py:318
CREATE TABLE IF NOT EXISTS public.demand_technical_quote_turns (
    tenant_id                 uuid        NOT NULL,
    quote_case_id             text        NOT NULL,
    revision_label            text        NOT NULL,
    lifecycle_stage           text        NOT NULL,
    v_intake                  integer     NOT NULL DEFAULT 0,
    v_compliance              integer     NOT NULL DEFAULT 0,
    v_bom                     integer     NOT NULL DEFAULT 0,
    v_sourcing                integer     NOT NULL DEFAULT 0,
    v_pricing                 integer     NOT NULL DEFAULT 0,
    v_terms                   integer     NOT NULL DEFAULT 0,
    v_proposal                integer     NOT NULL DEFAULT 0,
    pinned_cartridge_sha256   text        NOT NULL,
    snapshot_sha256           text        NOT NULL,
    notary_grant_id           text        NOT NULL,
    ed25519_commit_sig_hex    text        NOT NULL,
    committed_wal_lsn         pg_lsn      NOT NULL DEFAULT pg_current_wal_lsn(),
    state_summary_json        jsonb       NOT NULL DEFAULT '{}'::jsonb,
    claim_check_blob_uri      text,
    committed_at_utc          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_technical_quote_turns PRIMARY KEY (tenant_id, quote_case_id, revision_label),
    -- 058:127 / 064 contract (supply_migration_commutativity_contracts.py:1130)
    CONSTRAINT chk_dtqt_claim_check_blob_uri_canonical CHECK (
        claim_check_blob_uri IS NULL OR (
            claim_check_blob_uri ~ '^blob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
            AND position('..' IN claim_check_blob_uri) = 0
            AND split_part(claim_check_blob_uri, '/', 4) = tenant_id::text))
);

-- evidence: postgres_demand_job_queue_adapter.py:1309, postgres_quote_case_repository.py:1214
CREATE TABLE IF NOT EXISTS public.demand_transactional_outbox (
    outbox_seq             bigint      GENERATED BY DEFAULT AS IDENTITY,
    event_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    quote_case_uuid        uuid        NOT NULL,
    revision_label         text        NOT NULL,
    event_type             text        NOT NULL,
    event_idempotency_key  text        NOT NULL,
    payload_json           jsonb       NOT NULL DEFAULT '{}'::jsonb,
    w3c_traceparent        text,
    status                 text        NOT NULL DEFAULT 'PENDING',
    lease_owner            text,
    lease_token            bigint      NOT NULL DEFAULT 0,
    lease_expires_at       timestamptz,
    attempt_count          integer     NOT NULL DEFAULT 0,
    max_attempts           integer     NOT NULL DEFAULT 10,
    processed_at_utc       timestamptz,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_transactional_outbox PRIMARY KEY (outbox_seq),
    CONSTRAINT uq_demand_transactional_outbox_event UNIQUE (tenant_id, event_id),
    CONSTRAINT chk_demand_transactional_outbox_status CHECK (
        status IN ('PENDING', 'LEASED', 'PROCESSED', 'DEAD_LETTER'))
);
CREATE INDEX IF NOT EXISTS ix_demand_transactional_outbox_claim
    ON public.demand_transactional_outbox (tenant_id, outbox_seq)
    WHERE status IN ('PENDING', 'LEASED');
CREATE INDEX IF NOT EXISTS ix_demand_transactional_outbox_case_type
    ON public.demand_transactional_outbox (tenant_id, quote_case_uuid, revision_label, event_type, outbox_seq DESC);
CREATE INDEX IF NOT EXISTS ix_demand_transactional_outbox_idem
    ON public.demand_transactional_outbox (tenant_id, event_idempotency_key);

-- evidence: postgres_quote_case_repository.py:1847
CREATE TABLE IF NOT EXISTS public.demand_signal_inbox (
    signal_seq       bigint      GENERATED BY DEFAULT AS IDENTITY,
    tenant_id        uuid        NOT NULL,
    quote_case_uuid  uuid        NOT NULL,
    revision_label   text        NOT NULL,
    signal_kind      text        NOT NULL,
    payload_json     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    payload_sha256   text        NOT NULL,
    issued_by_oid    uuid        NOT NULL,
    created_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_signal_inbox PRIMARY KEY (signal_seq)
);
CREATE INDEX IF NOT EXISTS ix_demand_signal_inbox_case
    ON public.demand_signal_inbox (tenant_id, quote_case_uuid, revision_label, signal_seq);

-- ---------------------------------------------------------------------------------------------
-- Job queue
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_demand_job_queue_adapter.py:216, :354, :1119
CREATE TABLE IF NOT EXISTS public.demand_rfq_jobs (
    job_id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    quote_case_uuid         uuid        NOT NULL,
    revision_label          text        NOT NULL,
    preemption_epoch        integer     NOT NULL DEFAULT 1,
    job_priority_band       smallint    NOT NULL DEFAULT 2,
    job_kind                text        NOT NULL,
    execution_mode          text        NOT NULL,
    status                  text        NOT NULL DEFAULT 'QUEUED',
    attempt_count           integer     NOT NULL DEFAULT 0,
    max_attempts            integer     NOT NULL DEFAULT 5,
    lease_owner_id          text,
    lease_token             bigint      NOT NULL DEFAULT 0,
    lease_expires_at        timestamptz,
    lease_heartbeat_at_utc  timestamptz,
    traceparent             text,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_rfq_jobs PRIMARY KEY (job_id),
    CONSTRAINT chk_demand_rfq_jobs_job_kind CHECK (
        job_kind IN ('PACKET_AIRLOCK_AND_LIFT', 'COPILOT_SYNTHESIS_TURN', 'PROPOSAL_OUTBOX_RENDER', 'RFI_PACK_RENDER')),
    CONSTRAINT chk_demand_rfq_jobs_execution_mode CHECK (
        execution_mode IN ('INSTANT_DRAIN', 'DURABLE_KEDA_WORKER')),
    CONSTRAINT chk_demand_rfq_jobs_status CHECK (
        status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE', 'COMPLETED', 'SUPERSEDED_IN_FLIGHT', 'DEAD_LETTER', 'CANCELLED'))
);
CREATE INDEX IF NOT EXISTS ix_demand_rfq_jobs_claim
    ON public.demand_rfq_jobs (tenant_id, created_at)
    WHERE status IN ('QUEUED', 'RUNNING', 'FAILED_RETRYABLE');
CREATE INDEX IF NOT EXISTS ix_demand_rfq_jobs_case
    ON public.demand_rfq_jobs (tenant_id, quote_case_uuid, revision_label, created_at);

-- evidence: postgres_demand_job_queue_adapter.py:407, :1031 (WORM progress cursor)
CREATE TABLE IF NOT EXISTS public.demand_job_progress_events (
    progress_seq           bigint      GENERATED BY DEFAULT AS IDENTITY,
    tenant_id              uuid        NOT NULL,
    quote_case_uuid        uuid        NOT NULL,
    revision_label         text        NOT NULL,
    job_id                 uuid        NOT NULL,
    event_code             text        NOT NULL,
    quiescent_after_event  boolean     NOT NULL DEFAULT false,
    payload_json           jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_job_progress_events PRIMARY KEY (progress_seq)
);
CREATE INDEX IF NOT EXISTS ix_demand_job_progress_events_case
    ON public.demand_job_progress_events (tenant_id, quote_case_uuid, revision_label, progress_seq);
CREATE INDEX IF NOT EXISTS ix_demand_job_progress_events_job
    ON public.demand_job_progress_events (tenant_id, job_id, progress_seq);

-- ---------------------------------------------------------------------------------------------
-- Intake: uploads, artifacts, OCR, anchors
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_demand_intake_and_projection_adapter.py:911, :1072, :4310
CREATE TABLE IF NOT EXISTS public.demand_upload_sessions (
    tenant_id                 uuid        NOT NULL,
    upload_id                 uuid        NOT NULL,
    quote_case_uuid           uuid        NOT NULL,
    revision_label            text        NOT NULL,
    actor_entra_oid           uuid        NOT NULL,
    original_filename         text        NOT NULL,
    normalized_relative_path  text        NOT NULL,
    declared_mime_type        text        NOT NULL,
    declared_byte_size        bigint      NOT NULL,
    client_claimed_sha256     text        NOT NULL,
    upload_lane               text        NOT NULL,
    staging_blob_path         text,
    quarantine_blob_uri       text,
    session_status            text        NOT NULL DEFAULT 'SAS_ISSUED',
    sas_expires_at_utc        timestamptz,
    enqueued_job_id           uuid,
    committed_at_utc          timestamptz,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_upload_sessions PRIMARY KEY (tenant_id, upload_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_upload_sessions_sha
    ON public.demand_upload_sessions (tenant_id, quote_case_uuid, client_claimed_sha256);

-- evidence: postgres_demand_intake_and_projection_adapter.py:1149, :3926
CREATE TABLE IF NOT EXISTS public.demand_case_artifacts (
    tenant_id                     uuid        NOT NULL,
    artifact_id                   uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid               uuid        NOT NULL,
    revision_label                text        NOT NULL,
    sha256                        text        NOT NULL,
    normalized_relative_path      text        NOT NULL,
    original_filename             text        NOT NULL,
    declared_mime_type            text,
    byte_size                     bigint,
    hash_verified_by_server       boolean     NOT NULL DEFAULT false,
    artifact_role                 text,
    authority_tier                smallint,
    airlock_disposition           text,
    post_ocr_verification_state   text,
    diagnostic_code               text,
    page_count                    integer,
    gate0_completed_at_utc        timestamptz,
    quarantine_blob_uri           text,
    sanitized_blob_uri            text,
    redacted_projection_blob_uri  text,
    redacted_projection_sha256    text,
    uploaded_by_entra_oid         uuid,
    ingest_daemon_id              uuid,
    mail_received_at_utc          timestamptz,
    created_at_utc                timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_case_artifacts PRIMARY KEY (tenant_id, artifact_id),
    CONSTRAINT uq_demand_case_artifacts_sha_path UNIQUE (tenant_id, quote_case_uuid, sha256, normalized_relative_path)
);
CREATE INDEX IF NOT EXISTS ix_demand_case_artifacts_revision
    ON public.demand_case_artifacts (tenant_id, quote_case_uuid, revision_label, created_at_utc);

-- evidence: postgres_demand_intake_and_projection_adapter.py:2902
CREATE TABLE IF NOT EXISTS public.demand_ocr_subbatch_checkpoints (
    tenant_id              uuid        NOT NULL,
    quote_case_uuid        uuid        NOT NULL,
    artifact_id            uuid        NOT NULL,
    extraction_gen         integer     NOT NULL DEFAULT 1,
    subbatch_index         integer     NOT NULL,
    page_indices           integer[]   NOT NULL DEFAULT '{}'::integer[],
    unit_sha256s           text[]      NOT NULL DEFAULT '{}'::text[],
    engine_fingerprint     text        NOT NULL,
    normalizer_version     integer     NOT NULL DEFAULT 1,
    subbatch_status        text        NOT NULL DEFAULT 'PENDING',
    billed_pages_count     integer     NOT NULL DEFAULT 0,
    cache_hit_pages_count  integer     NOT NULL DEFAULT 0,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    updated_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_ocr_subbatch_checkpoints
        PRIMARY KEY (tenant_id, quote_case_uuid, artifact_id, extraction_gen, subbatch_index)
);
CREATE INDEX IF NOT EXISTS ix_demand_ocr_subbatch_checkpoints_artifact
    ON public.demand_ocr_subbatch_checkpoints (tenant_id, artifact_id);

-- evidence: postgres_demand_intake_and_projection_adapter.py:589, :756 (no writer in code)
CREATE TABLE IF NOT EXISTS public.demand_page_extraction_cache (
    cache_entry_id      uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id           uuid        NOT NULL,
    unit_sha256         text        NOT NULL,
    engine_fingerprint  text        NOT NULL,
    normalizer_version  integer     NOT NULL DEFAULT 1,
    extractor_version   text        NOT NULL,
    page_png_blob_uri   text,
    raw_ocr_blob_uri    text,
    anchors_blob_uri    text,
    anchor_count        integer     NOT NULL DEFAULT 0,
    optical_conf_bps    integer     NOT NULL DEFAULT 0,
    created_at_utc      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_page_extraction_cache PRIMARY KEY (cache_entry_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_page_extraction_cache_unit
    ON public.demand_page_extraction_cache (tenant_id, unit_sha256, created_at_utc DESC);

-- evidence: postgres_quote_case_repository.py:1436, postgres_demand_intake_and_projection_adapter.py:529
CREATE TABLE IF NOT EXISTS public.demand_spatial_anchors (
    anchor_id         uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id         uuid        NOT NULL,
    quote_case_uuid   uuid        NOT NULL,
    artifact_id       uuid        NOT NULL,
    extraction_gen    integer     NOT NULL DEFAULT 1,
    unit_index        integer     NOT NULL,
    unit_sha256       text        NOT NULL,
    block_lexorank    text        NOT NULL,
    anchor_kind       text        NOT NULL,
    x0_bps            integer     NOT NULL,
    y0_bps            integer     NOT NULL,
    x1_bps            integer     NOT NULL,
    y1_bps            integer     NOT NULL,
    poly8_bps         smallint[],
    optical_conf_bps  integer     NOT NULL,
    is_active_anchor  boolean     NOT NULL DEFAULT true,
    coord_payload     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at_utc    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_spatial_anchors PRIMARY KEY (anchor_id),
    CONSTRAINT uq_demand_spatial_anchors_block
        UNIQUE (tenant_id, artifact_id, extraction_gen, unit_index, block_lexorank)
);
CREATE INDEX IF NOT EXISTS ix_demand_spatial_anchors_unit
    ON public.demand_spatial_anchors (tenant_id, unit_sha256, created_at_utc DESC);

-- evidence: postgres_demand_intake_and_projection_adapter.py:1194, :1496
CREATE TABLE IF NOT EXISTS public.demand_chiral_column_fingerprints (
    fingerprint_id                 uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                      uuid        NOT NULL,
    quote_case_uuid                uuid        NOT NULL,
    artifact_id                    uuid        NOT NULL,
    column_id                      text        NOT NULL,
    column_coord                   text        NOT NULL,
    header_text                    text        NOT NULL,
    left_neighbor_header           text,
    right_neighbor_header          text,
    excel_number_format            text        NOT NULL,
    non_null_row_count             integer     NOT NULL DEFAULT 0,
    magnitude_band                 text        NOT NULL,
    zero_or_fifty_paise_ratio_bps  integer     NOT NULL DEFAULT 0,
    masked_shape_samples           text[]      NOT NULL DEFAULT '{}'::text[],
    tainted_formula_count          integer     NOT NULL DEFAULT 0,
    break_glass_available          boolean     NOT NULL DEFAULT false,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_chiral_column_fingerprints PRIMARY KEY (fingerprint_id),
    CONSTRAINT uq_demand_chiral_column_fingerprints_coord UNIQUE (tenant_id, artifact_id, column_coord)
);
CREATE INDEX IF NOT EXISTS ix_demand_chiral_column_fingerprints_case
    ON public.demand_chiral_column_fingerprints (tenant_id, quote_case_uuid, created_at_utc);

-- evidence: postgres_demand_intake_and_projection_adapter.py:2530
CREATE TABLE IF NOT EXISTS public.demand_incoming_addendum_staging (
    tenant_id              uuid        NOT NULL,
    addendum_id            uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid        uuid        NOT NULL,
    target_revision_label  text,
    source_artifact_id     uuid,
    source_channel         text        NOT NULL,
    triage_state           text        NOT NULL DEFAULT 'STAGED_UNTRIAGED',
    created_by_oid         uuid,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_incoming_addendum_staging PRIMARY KEY (tenant_id, addendum_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_incoming_addendum_staging_case
    ON public.demand_incoming_addendum_staging (tenant_id, quote_case_uuid, created_at_utc);

-- ---------------------------------------------------------------------------------------------
-- Case triage, notes, RFI
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_demand_intake_and_projection_adapter.py:1352, :2169
CREATE TABLE IF NOT EXISTS public.demand_case_triage_audit_events (
    audit_event_id     uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id          uuid        NOT NULL,
    quote_case_uuid    uuid        NOT NULL,
    actor_entra_oid    uuid        NOT NULL,
    action_kind        text        NOT NULL,
    before_state_json  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    after_state_json   jsonb       NOT NULL DEFAULT '{}'::jsonb,
    reason_note        text,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_case_triage_audit_events PRIMARY KEY (audit_event_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_case_triage_audit_events_case
    ON public.demand_case_triage_audit_events (tenant_id, quote_case_uuid, action_kind);

-- evidence: postgres_demand_intake_and_projection_adapter.py:2384
CREATE TABLE IF NOT EXISTS public.demand_case_call_notes (
    tenant_id            uuid        NOT NULL,
    note_id              uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid      uuid        NOT NULL,
    revision_label       text,
    author_entra_oid     uuid        NOT NULL,
    author_display_name  text        NOT NULL,
    call_channel         text        NOT NULL,
    note_body            text        NOT NULL,
    wall1_verified       boolean     NOT NULL DEFAULT false,
    created_at_utc       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_case_call_notes PRIMARY KEY (tenant_id, note_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_case_call_notes_case
    ON public.demand_case_call_notes (tenant_id, quote_case_uuid, created_at_utc);

-- evidence: postgres_demand_intake_and_projection_adapter.py:1234 (no writer in code)
CREATE TABLE IF NOT EXISTS public.demand_rfi_packets (
    tenant_id        uuid        NOT NULL,
    rfi_pack_id      uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid  uuid        NOT NULL,
    revision_label   text        NOT NULL,
    created_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_rfi_packets PRIMARY KEY (tenant_id, rfi_pack_id)
);

-- evidence: postgres_demand_intake_and_projection_adapter.py:1234 (no writer in code)
CREATE TABLE IF NOT EXISTS public.demand_buyer_rfi_items (
    tenant_id       uuid        NOT NULL,
    rfi_item_id     uuid        NOT NULL DEFAULT gen_random_uuid(),
    rfi_pack_id     uuid        NOT NULL,
    spec_group_id   text,
    item_status     text        NOT NULL DEFAULT 'OPEN_AWAITING_BUYER',
    created_at_utc  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_buyer_rfi_items PRIMARY KEY (tenant_id, rfi_item_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_buyer_rfi_items_pack
    ON public.demand_buyer_rfi_items (tenant_id, rfi_pack_id);

-- evidence: postgres_demand_intake_and_projection_adapter.py:1251
CREATE TABLE IF NOT EXISTS public.demand_buyer_rfi_reply_links (
    tenant_id                uuid        NOT NULL,
    rfi_pack_id              uuid        NOT NULL,
    rfi_item_id              uuid        NOT NULL,
    reply_artifact_id        uuid        NOT NULL,
    unblocked_spec_group_id  text,
    linked_by_oid            uuid        NOT NULL,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_buyer_rfi_reply_links PRIMARY KEY (tenant_id, rfi_item_id, reply_artifact_id)
);

-- ---------------------------------------------------------------------------------------------
-- Synthesis: clusters, tombstones, assist prompts, exclusions
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_quote_case_repository.py:1531
CREATE TABLE IF NOT EXISTS public.demand_configured_clusters (
    configured_cluster_id          uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                      uuid        NOT NULL,
    quote_case_uuid                uuid        NOT NULL,
    revision_label                 text        NOT NULL,
    cluster_uuid                   uuid        NOT NULL,
    spec_group_id                  text        NOT NULL,
    selected_family_code           text        NOT NULL,
    synthesized_model_code         text,
    warrant_classification         text        NOT NULL,
    preference_rank_tuple          integer[]   NOT NULL DEFAULT '{0,0,0}'::integer[],
    family_c1_morphology_sha256    text        NOT NULL,
    family_c2_physics_cert_sha256  text        NOT NULL,
    family_c3_escape_drg_sha256    text        NOT NULL,
    family_c4_pref_template_sha256 text        NOT NULL,
    epoch_recall_lock_state        text        NOT NULL DEFAULT 'CLEAR',
    cegar_cycles_executed          integer     NOT NULL DEFAULT 0,
    optical_construction_scope     text        NOT NULL DEFAULT 'NON_OPTICAL_INSTRUMENT',
    sourcing_channel               text        NOT NULL DEFAULT 'IN_HOUSE_MANUFACTURED',
    governing_lead_time_tier       text        NOT NULL DEFAULT 'STD_2_4_WKS',
    governing_min_weeks            integer     NOT NULL DEFAULT 2,
    governing_max_weeks            integer     NOT NULL DEFAULT 4,
    statutory_witness_adder_weeks  integer     NOT NULL DEFAULT 0,
    oem_origin_iso2                text,
    oem_cert_expiry_warning        text,
    rma_rtb_notice                 text,
    mandatory_barrier_codes        text[]      NOT NULL DEFAULT '{}'::text[],
    matched_subvendor_artifact_ids uuid[]      NOT NULL DEFAULT '{}'::uuid[],
    commercial_scope_mode          text        NOT NULL DEFAULT 'TECHNICAL_ONLY_QUOTED_SEPARATELY',
    unit_price_inr                 numeric,
    extended_price_inr             numeric,
    v2_pricing_hook_bundle_json    jsonb       NOT NULL DEFAULT '{}'::jsonb,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_configured_clusters PRIMARY KEY (configured_cluster_id),
    CONSTRAINT uq_demand_configured_clusters_cluster
        UNIQUE (tenant_id, quote_case_uuid, revision_label, cluster_uuid)
);

-- evidence: postgres_quote_case_repository.py:1636
CREATE TABLE IF NOT EXISTS public.demand_negative_tombstones (
    tombstone_id                uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                   uuid        NOT NULL,
    quote_case_uuid             uuid        NOT NULL,
    revision_label              text        NOT NULL,
    spec_group_id               text        NOT NULL,
    candidate_signature_sha256  text        NOT NULL,
    rule_or_loop_code           text        NOT NULL,
    loop_origin                 text        NOT NULL,
    c_fuel_remaining            integer     NOT NULL DEFAULT 0,
    prior_lyapunov_tuple        integer[]   NOT NULL DEFAULT '{}'::integer[],
    invalidated_at_utc          timestamptz,
    invalidated_reason          text,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_negative_tombstones PRIMARY KEY (tombstone_id),
    CONSTRAINT uq_demand_negative_tombstones_candidate UNIQUE (
        tenant_id, quote_case_uuid, revision_label, spec_group_id, candidate_signature_sha256, rule_or_loop_code)
);

-- evidence: postgres_quote_case_repository.py:1722, :1760
CREATE TABLE IF NOT EXISTS public.demand_engineer_assist_prompts (
    tenant_id                      uuid        NOT NULL,
    assist_prompt_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                uuid        NOT NULL,
    revision_label                 text        NOT NULL,
    turn_seq                       bigint      NOT NULL DEFAULT 0,
    spec_group_id                  text        NOT NULL,
    reason_kind                    text        NOT NULL,
    is_safety_or_conflict_blocker  boolean     NOT NULL DEFAULT false,
    unblocking_tag_count           integer     NOT NULL DEFAULT 0,
    confidence_deficit_bps         integer     NOT NULL DEFAULT 0,
    lexorank_order                 text        NOT NULL,
    prompt_status                  text        NOT NULL DEFAULT 'OPEN',
    resolution_payload_json        jsonb,
    resolved_by_oid                uuid,
    resolved_at_utc                timestamptz,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_engineer_assist_prompts PRIMARY KEY (tenant_id, assist_prompt_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_engineer_assist_prompts_open
    ON public.demand_engineer_assist_prompts (tenant_id, quote_case_uuid, revision_label, lexorank_order)
    WHERE prompt_status = 'OPEN';

-- evidence: postgres_quote_case_repository.py:1807
CREATE TABLE IF NOT EXISTS public.demand_enquiry_precedent_exclusions (
    tenant_id         uuid        NOT NULL,
    quote_case_uuid   uuid        NOT NULL,
    revision_label    text        NOT NULL,
    attribution_kind  text        NOT NULL,
    source_record_id  text        NOT NULL,
    control_state     text        NOT NULL,
    excluded_by_oid   uuid        NOT NULL,
    created_at_utc    timestamptz NOT NULL DEFAULT now(),
    updated_at_utc    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_enquiry_precedent_exclusions
        PRIMARY KEY (tenant_id, quote_case_uuid, revision_label, attribution_kind, source_record_id)
);

-- ---------------------------------------------------------------------------------------------
-- Authority pins (036) and PO reconciliation (038 / 074)
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_demand_intake_and_projection_adapter.py:3358, :3558; custom_engineering_signoff.py:50
CREATE TABLE IF NOT EXISTS public.demand_authority_pins (
    tenant_id                        uuid        NOT NULL,
    pin_id                           uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                  uuid        NOT NULL,
    revision_label                   text        NOT NULL,
    spec_group_id                    text        NOT NULL,
    slot_id                          text,
    pin_kind                         text        NOT NULL,
    checklist_answers_json           jsonb       NOT NULL DEFAULT '[]'::jsonb,
    engineering_justification        text        NOT NULL,
    premise_constraint_hash          text        NOT NULL,
    pinned_epoch_sha256              text,
    escape_escalation_tier           text,
    authority_tech_rank              smallint    NOT NULL DEFAULT 0,
    authority_comm_rank              smallint    NOT NULL DEFAULT 0,
    authority_legal_rank             smallint    NOT NULL DEFAULT 0,
    proposer_entra_oid               uuid        NOT NULL,
    proposer_auth_mode               text        NOT NULL DEFAULT 'ENTRA_OIDC_V2',
    proposer_token_uti_sha256        text,
    proposer_auth_age_seconds        integer,
    countersigner_entra_oid          uuid,
    countersigner_token_uti_sha256   text,
    countersigner_auth_age_seconds   integer,
    governance_proposal_id           uuid,
    notary_key_id                    text,
    ed25519_sig_hex                  text,
    pin_lifecycle_state              text        NOT NULL DEFAULT 'PENDING_RND_COUNTERSIGN',
    countersign_requested_at_utc     timestamptz,
    countersign_expires_at_utc       timestamptz,
    created_at_utc                   timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_authority_pins PRIMARY KEY (tenant_id, pin_id),
    CONSTRAINT chk_demand_authority_pins_lifecycle_state CHECK (pin_lifecycle_state IN (
        'PENDING_RND_COUNTERSIGN', 'RATIFIED_ACTIVE', 'STALE_PREMISE_REQUIRES_RECONFIRM', 'SUPERSEDED', 'REVOKED'))
);
CREATE INDEX IF NOT EXISTS ix_demand_authority_pins_revision
    ON public.demand_authority_pins (tenant_id, quote_case_uuid, revision_label, created_at_utc);
CREATE INDEX IF NOT EXISTS ix_demand_authority_pins_pending
    ON public.demand_authority_pins (tenant_id, created_at_utc)
    WHERE pin_lifecycle_state = 'PENDING_RND_COUNTERSIGN';

-- evidence: postgres_demand_intake_and_projection_adapter.py:4041; override_and_epoch_governance.py:275; migrations/074
CREATE TABLE IF NOT EXISTS public.demand_po_reconciliations (
    tenant_id                            uuid        NOT NULL,
    reconciliation_id                    uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                      uuid        NOT NULL,
    revision_label                       text        NOT NULL,
    po_reference_no                      text        NOT NULL,
    verdict                              text        NOT NULL,
    p1_technical_containment_passed      boolean     NOT NULL,
    p2_waiver_survival_passed            boolean     NOT NULL,
    p3_gtc_and_zero_holds_passed         boolean     NOT NULL,
    p4_physical_lot_conservation_passed  boolean     NOT NULL,
    commercial_severability_mode         text        NOT NULL,
    epoch_fence_passed                   boolean     NOT NULL,
    mismatch_details_json                jsonb       NOT NULL DEFAULT '[]'::jsonb,
    episodic_eligible_slot_ids           text[]      NOT NULL DEFAULT '{}'::text[],
    reconciled_by_entra_oid              uuid        NOT NULL,
    notary_key_id                        text,
    notary_ed25519_sig_hex               text,
    po_document_sha256                   text,
    redacted_po_blob_uri                 text,
    created_at_utc                       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_po_reconciliations PRIMARY KEY (tenant_id, reconciliation_id),
    CONSTRAINT chk_demand_po_reconciliations_verdict CHECK (verdict IN (
        'CLOSED_WON_VERIFIED',
        'BLOCKED_EPOCH_SAFETY_RECALL',
        'BLOCKED_OPEN_CONDITIONAL_HOLDS',
        'REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK',
        'REJECTED_WAIVER_STRIPPED_BY_PO',
        'REJECTED_PO_GTC_CLAUSE_MISALIGNED',
        'REJECTED_TAG_OR_LOT_CONSERVATION_MISMATCH'))
);
CREATE INDEX IF NOT EXISTS ix_demand_po_reconciliations_revision
    ON public.demand_po_reconciliations (tenant_id, quote_case_uuid, revision_label);

-- evidence: postgres_installed_base_history_adapter.py:108 (no writer in code)
CREATE TABLE IF NOT EXISTS public.demand_installed_base_assets (
    tenant_id                uuid        NOT NULL,
    asset_uuid               uuid        NOT NULL DEFAULT gen_random_uuid(),
    buyer_account_id         uuid,
    serial_number            text,
    work_order_ref           text,
    prior_quote_ref          text,
    original_family_code     text        NOT NULL,
    original_model_code      text        NOT NULL,
    decoded_slot_pairs_json  jsonb       NOT NULL DEFAULT '[]'::jsonb,
    original_supply_date     date,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_installed_base_assets PRIMARY KEY (tenant_id, asset_uuid)
);
CREATE INDEX IF NOT EXISTS ix_demand_installed_base_assets_buyer
    ON public.demand_installed_base_assets (tenant_id, buyer_account_id);

-- evidence: postgres_demand_intake_and_projection_adapter.py:4124
CREATE TABLE IF NOT EXISTS public.demand_k3_gap_clusters (
    tenant_id             uuid        NOT NULL,
    cluster_id            uuid        NOT NULL DEFAULT gen_random_uuid(),
    family_code           text,
    gap_signature_sha256  text        NOT NULL,
    sample_count          integer     NOT NULL DEFAULT 1,
    summary_label         text,
    status                text        NOT NULL DEFAULT 'OBSERVED',
    first_seen_at_utc     timestamptz NOT NULL DEFAULT now(),
    last_seen_at_utc      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_k3_gap_clusters PRIMARY KEY (tenant_id, cluster_id),
    CONSTRAINT uq_demand_k3_gap_clusters_signature UNIQUE (tenant_id, gap_signature_sha256)
);

-- ---------------------------------------------------------------------------------------------
-- Deontic compliance (postgres_deontic_compliance_repository.py)
-- ---------------------------------------------------------------------------------------------

-- evidence: postgres_technical_sourcing_adapter.py:250 (no writer in code)
CREATE TABLE IF NOT EXISTS public.demand_deontic_clauses (
    clause_id             uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id             uuid        NOT NULL,
    quote_case_uuid       uuid        NOT NULL,
    revision_label        text        NOT NULL,
    attribute_key         text        NOT NULL,
    canonical_value_text  text,
    created_at_utc        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_deontic_clauses PRIMARY KEY (clause_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_deontic_clauses_revision
    ON public.demand_deontic_clauses (tenant_id, quote_case_uuid, revision_label);

-- evidence: postgres_deontic_compliance_repository.py:265, :385
CREATE TABLE IF NOT EXISTS public.demand_compliance_verdicts (
    tenant_id                     uuid        NOT NULL,
    verdict_id                    uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid               uuid        NOT NULL,
    revision_label                text        NOT NULL,
    v_compliance                  integer     NOT NULL,
    line_uuid                     uuid,
    clause_id                     uuid,
    attribute_key                 text        NOT NULL,
    verdict_state                 text        NOT NULL,
    epistemic_regime              text        NOT NULL,
    wald_short_circuit_triggered  boolean     NOT NULL DEFAULT false,
    diagnostic_payload_json       jsonb       NOT NULL DEFAULT '{}'::jsonb,
    ex_barrier_disposition        text,
    created_at_utc                timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_compliance_verdicts PRIMARY KEY (tenant_id, verdict_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_compliance_verdicts_revision
    ON public.demand_compliance_verdicts (tenant_id, quote_case_uuid, revision_label, v_compliance);

-- evidence: postgres_deontic_compliance_repository.py:297, :400
CREATE TABLE IF NOT EXISTS public.demand_toxic_input_anomalies (
    tenant_id                   uuid        NOT NULL,
    anomaly_id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid             uuid        NOT NULL,
    revision_label              text        NOT NULL,
    v_compliance                integer     NOT NULL,
    line_uuid                   uuid,
    anomaly_code                text        NOT NULL,
    attention                   text        NOT NULL,
    observed_raw_value          text,
    violated_bound_or_peer_ref  text,
    source_span_ids             text[]      NOT NULL DEFAULT '{}'::text[],
    blocks_solver               boolean     NOT NULL DEFAULT false,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_toxic_input_anomalies PRIMARY KEY (tenant_id, anomaly_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_toxic_input_anomalies_revision
    ON public.demand_toxic_input_anomalies (tenant_id, quote_case_uuid, revision_label, v_compliance);

-- evidence: postgres_deontic_compliance_repository.py:343, :415
CREATE TABLE IF NOT EXISTS public.demand_technical_assumptions (
    tenant_id                         uuid        NOT NULL,
    assumption_id                     uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                   uuid        NOT NULL,
    revision_label                    text        NOT NULL,
    v_compliance                      integer     NOT NULL,
    line_uuid                         uuid        NOT NULL,
    attribute_key                     text        NOT NULL,
    derived_or_default_value          text        NOT NULL,
    unit_code                         text,
    derivation_or_policy_id           text        NOT NULL,
    disclosed_in_assumption_schedule  boolean     NOT NULL DEFAULT false,
    assumption_jcs_sha256             text        NOT NULL,
    created_at_utc                    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_technical_assumptions PRIMARY KEY (tenant_id, assumption_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_technical_assumptions_revision
    ON public.demand_technical_assumptions (tenant_id, quote_case_uuid, revision_label, v_compliance);

-- evidence: postgres_deontic_compliance_repository.py:521, :563
CREATE TABLE IF NOT EXISTS public.demand_case_parties (
    tenant_id                          uuid        NOT NULL,
    party_id                           uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                    uuid        NOT NULL,
    party_role                         text        NOT NULL,
    legal_name                         text        NOT NULL,
    country_iso2                       text        NOT NULL,
    tax_jurisdiction_subdivision_code  text,
    tax_registration_id                text,
    partner_profile_id                 uuid,
    created_at_utc                     timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_case_parties PRIMARY KEY (tenant_id, party_id),
    CONSTRAINT uq_demand_case_parties_role UNIQUE (tenant_id, quote_case_uuid, party_role)
);

-- evidence: postgres_deontic_compliance_repository.py:610
CREATE TABLE IF NOT EXISTS public.demand_authority_supersession_receipts (
    tenant_id                   uuid        NOT NULL,
    receipt_id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid             uuid        NOT NULL,
    revision_label              text        NOT NULL,
    attribute_key               text        NOT NULL,
    winning_tier                smallint    NOT NULL,
    superseded_tier             smallint    NOT NULL,
    winning_clause_ref          text        NOT NULL,
    superseded_clause_ref       text        NOT NULL,
    waiver_code                 text,
    winning_value_canonical     text,
    superseded_value_canonical  text,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_authority_supersession_receipts PRIMARY KEY (tenant_id, receipt_id)
);

-- evidence: postgres_deontic_compliance_repository.py:665, :703
CREATE TABLE IF NOT EXISTS public.demand_conflict_resolutions (
    tenant_id                           uuid        NOT NULL,
    conflict_id                         uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                     uuid        NOT NULL,
    revision_label                      text        NOT NULL,
    attribute_key                       text        NOT NULL,
    authority_tier                      smallint    NOT NULL,
    unsat_core_clause_refs              text[]      NOT NULL DEFAULT '{}'::text[],
    unsat_core_json                     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    recommended_strictest_meet_summary  text,
    resolution_status                   text        NOT NULL DEFAULT 'OPEN_REQUIRES_ENGINEER_PICK',
    selected_clause_ref                 text,
    rationale_note                      text,
    resolved_by_entra_oid               uuid,
    resolved_token_uti                  text,
    resolved_at_utc                     timestamptz,
    created_at_utc                      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_conflict_resolutions PRIMARY KEY (tenant_id, conflict_id)
);

-- evidence: postgres_deontic_compliance_repository.py:747, :791
CREATE TABLE IF NOT EXISTS public.demand_commercial_handoff_items (
    tenant_id                              uuid        NOT NULL,
    handoff_item_id                        uuid        NOT NULL DEFAULT gen_random_uuid(),
    quote_case_uuid                        uuid        NOT NULL,
    revision_label                         text        NOT NULL,
    recorded_in_v_terms                    integer     NOT NULL DEFAULT 0,
    clause_ref                             text        NOT NULL,
    clause_category                        text        NOT NULL,
    gtc_channel                            text,
    risk_severity                          text        NOT NULL,
    summary_text                           text        NOT NULL,
    require_explicit_deviation_table_copy  boolean     NOT NULL DEFAULT false,
    suppress_local_agent_footer            boolean     NOT NULL DEFAULT false,
    source_anchor_id                       uuid,
    classification_conf_bps                integer     NOT NULL DEFAULT 0,
    created_at_utc                         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_demand_commercial_handoff_items PRIMARY KEY (tenant_id, handoff_item_id)
);
CREATE INDEX IF NOT EXISTS ix_demand_commercial_handoff_items_revision
    ON public.demand_commercial_handoff_items (tenant_id, quote_case_uuid, revision_label, created_at_utc);

-- ---------------------------------------------------------------------------------------------
-- WORM (append-only) guards: UPDATE/DELETE rejected on ledger-style tables.
-- ---------------------------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.trg_demand_quote_core_reject_worm_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $fn$
BEGIN
    RAISE EXCEPTION 'WORM_IMMUTABLE: % on %.% is not allowed', TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = '55000';
END
$fn$;

DROP TRIGGER IF EXISTS trg_demand_quote_worm_ledger_worm ON public.demand_quote_worm_ledger;
CREATE TRIGGER trg_demand_quote_worm_ledger_worm
    BEFORE UPDATE OR DELETE ON public.demand_quote_worm_ledger
    FOR EACH ROW EXECUTE FUNCTION public.trg_demand_quote_core_reject_worm_mutation();

DROP TRIGGER IF EXISTS trg_demand_frozen_quote_snapshots_worm ON public.demand_frozen_quote_snapshots;
CREATE TRIGGER trg_demand_frozen_quote_snapshots_worm
    BEFORE UPDATE OR DELETE ON public.demand_frozen_quote_snapshots
    FOR EACH ROW EXECUTE FUNCTION public.trg_demand_quote_core_reject_worm_mutation();

DROP TRIGGER IF EXISTS trg_demand_job_progress_events_worm ON public.demand_job_progress_events;
CREATE TRIGGER trg_demand_job_progress_events_worm
    BEFORE UPDATE OR DELETE ON public.demand_job_progress_events
    FOR EACH ROW EXECUTE FUNCTION public.trg_demand_quote_core_reject_worm_mutation();


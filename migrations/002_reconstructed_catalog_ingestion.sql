-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: catalog ingestion. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- =============================================================================
-- Area A: catalog ingestion (Stage W1..W5 arrival, optical extraction, triage,
-- cohort barrier, Door-D3 discovery) + platform fenced job queue.
-- Reconstructed from the SQL the code runs. Idempotent.
-- Not created here (query-local names, not tables): `j` (alias of
-- supply_ingestion_jobs / platform_fenced_jobs), `ready_base` (CTE in
-- pg_corpus_triage_repository.py:1992).
-- Depends on G-owned objects at RUNTIME only (not at load): sequence
-- public.supply_job_progress_seq, function public.supply_post_dml_wal_lsn().
-- =============================================================================

-- ---------------------------------------------------------------------------
-- supply_upload_batches
-- evidence: src/adapters/driven/catalog_ingestion/pg_catalog_ingestion_repository.py:562
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_upload_batches (
    batch_id                 uuid        PRIMARY KEY,
    tenant_id                uuid        NOT NULL,
    created_by_oid           uuid        NOT NULL,
    created_by_display       text        NOT NULL,
    door_kind                text        NOT NULL,
    batch_label              text        NOT NULL,
    batch_release_policy     text        NOT NULL,
    reextract_mode           text        NOT NULL DEFAULT 'NONE_SKIP_DUPLICATE',
    total_candidates         integer     NOT NULL DEFAULT 0,
    upload_required_count    integer     NOT NULL DEFAULT 0,
    dedup_skipped_count      integer     NOT NULL DEFAULT 0,
    ratified_manifest_pin_id uuid,
    progress_seq             bigint      NOT NULL,  -- filled by trg_supply_upload_batches_progress_seq
    w3c_traceparent          text,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    updated_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_sub_door_kind CHECK (door_kind IN
        ('D1_WEB_WORKBENCH_DROP', 'D2_CLI_AUTHENTICATED_SEEDER', 'D3_EXTERNAL_CONNECTOR_DISCOVERY')),
    CONSTRAINT chk_sub_batch_release_policy CHECK (batch_release_policy IN ('COHORT_BARRIER', 'SINGLE_ITEM_STP')),
    CONSTRAINT chk_sub_reextract_mode CHECK (reextract_mode IN
        ('NONE_SKIP_DUPLICATE', 'RENORMALIZE_FROM_RAW_CACHE', 'UPGRADE_ENGINE_DELIBERATE'))
);
CREATE INDEX IF NOT EXISTS ix_supply_upload_batches_tenant_created
    ON public.supply_upload_batches (tenant_id, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- supply_source_artifacts
-- evidence: src/adapters/driven/catalog_ingestion/pg_catalog_ingestion_repository.py:658
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_source_artifacts (
    artifact_id                 uuid        PRIMARY KEY,
    tenant_id                   uuid        NOT NULL,
    file_sha256                 char(64)    NOT NULL,
    original_filename           text        NOT NULL,
    relative_path               text        NOT NULL,
    declared_mime_type          text        NOT NULL,
    byte_size                   bigint      NOT NULL,
    artifact_class              text        NOT NULL,
    pipeline_target             text        NOT NULL,
    door_kind                   text        NOT NULL,
    quarantine_blob_uri         text,
    sanitized_blob_uri          text,
    page_or_unit_count          integer,
    active_extraction_gen       smallint    NOT NULL DEFAULT 1,
    active_extractor_version    text        NOT NULL DEFAULT 'pending-stage-w4',
    artifact_status             text        NOT NULL DEFAULT 'ARRIVED_STAGED_W2',
    requires_safety_countersign boolean     NOT NULL DEFAULT false,
    uploaded_by_oid             uuid        NOT NULL,
    uploaded_by_display         text        NOT NULL,
    worm_sealed_at_utc          timestamptz,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_source_artifacts_tenant_sha UNIQUE (tenant_id, file_sha256),
    CONSTRAINT chk_ssa_artifact_class CHECK (artifact_class IN
        ('CATALOG_OR_IOM_PDF', 'QA_STATUTORY_CERT_PDF', 'CORPORATE_OUTPUT_TEMPLATE', 'NORMATIVE_STANDARD_SEED')),
    CONSTRAINT chk_ssa_pipeline_target CHECK (pipeline_target IN
        ('STAGE_W4_PDF_LAYOUT_AND_TRIAGE', 'STAGE_W5_STATUTORY_CERT_WITH_SAFETY_COUNTERSIGN',
         'STAGE_W2_OPENXML_TEMPLATE_FASTPATH_ZERO_OCR', 'STAGE_W6_NORMATIVE_SEED_SAFETY_RATIFICATION')),
    CONSTRAINT chk_ssa_door_kind CHECK (door_kind IN
        ('D1_WEB_WORKBENCH_DROP', 'D2_CLI_AUTHENTICATED_SEEDER', 'D3_EXTERNAL_CONNECTOR_DISCOVERY')),
    -- 064 blob-URI closure (supply_migration_commutativity_contracts.py:1117), DUAL_LANE shape
    CONSTRAINT chk_ssa_quarantine_blob_uri_canonical CHECK (
        quarantine_blob_uri IS NULL OR (
            char_length(quarantine_blob_uri) <= 254
            AND quarantine_blob_uri ~ '^[!-~]+$'
            AND strpos(quarantine_blob_uri, '..') = 0
            AND strpos(quarantine_blob_uri, chr(92)) = 0
            AND quarantine_blob_uri !~* '(holdout|blind_holdout|unpaired)'
            AND quarantine_blob_uri ~ '^blob://(supply-airlock-quarantine|supply-sources-sanitized)/(staging/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+|[0-9a-f]{64})$'
            AND CASE
                    WHEN split_part(quarantine_blob_uri, '/', 4) = 'staging'
                        THEN split_part(quarantine_blob_uri, '/', 5) = tenant_id::text
                    WHEN split_part(quarantine_blob_uri, '/', 4) ~ '^[0-9a-f]{64}$' THEN true
                    ELSE split_part(quarantine_blob_uri, '/', 4) = tenant_id::text
                END
        )),
    -- 064 blob-URI closure (contracts.py:1118), TENANT_SEG4_STRICT
    CONSTRAINT chk_ssa_sanitized_blob_uri_canonical CHECK (
        sanitized_blob_uri IS NULL OR (
            char_length(sanitized_blob_uri) <= 254
            AND sanitized_blob_uri ~ '^[!-~]+$'
            AND strpos(sanitized_blob_uri, '..') = 0
            AND strpos(sanitized_blob_uri, chr(92)) = 0
            AND sanitized_blob_uri !~* '(holdout|blind_holdout|unpaired)'
            AND sanitized_blob_uri ~ '^blob://supply-sources-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
            AND split_part(sanitized_blob_uri, '/', 4) = tenant_id::text
        ))
);
CREATE INDEX IF NOT EXISTS ix_supply_source_artifacts_tenant_created
    ON public.supply_source_artifacts (tenant_id, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- supply_ingestion_jobs  (fenced SKIP LOCKED queue for Stage W1..W5)
-- evidence: src/adapters/driven/catalog_ingestion/pg_catalog_ingestion_repository.py:589
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_ingestion_jobs (
    job_id                         uuid        PRIMARY KEY,
    batch_id                       uuid        NOT NULL,
    tenant_id                      uuid        NOT NULL,
    artifact_id                    uuid,
    item_index                     integer     NOT NULL,
    original_filename              text        NOT NULL,
    relative_path                  text        NOT NULL,
    artifact_class                 text        NOT NULL,
    door_kind                      text        NOT NULL,
    upload_lane                    text        NOT NULL DEFAULT 'NONE',
    declared_byte_size             bigint      NOT NULL,
    client_claimed_sha256          char(64)    NOT NULL,
    verified_file_sha256           char(64),
    hash_verified_by_server        boolean     NOT NULL DEFAULT false,
    quarantine_blob_uri            text,
    reextract_mode                 text        NOT NULL DEFAULT 'NONE_SKIP_DUPLICATE',
    status                         text        NOT NULL,
    priority                       integer     NOT NULL DEFAULT 0,
    lease_owner                    text,
    lease_token                    bigint      NOT NULL DEFAULT 0,
    lease_expires_at               timestamptz,
    step_started_at                timestamptz,
    last_progress_at               timestamptz,
    attempt_count                  integer     NOT NULL DEFAULT 0,
    max_attempts                   integer     NOT NULL DEFAULT 3,
    completed_units                integer     NOT NULL DEFAULT 0,
    total_units                    integer     NOT NULL DEFAULT 1,
    progress_seq                   bigint      NOT NULL,  -- filled by trg_supply_ingestion_jobs_progress_seq
    w3c_traceparent                text,
    error_detail_json              jsonb       NOT NULL DEFAULT '{}'::jsonb,
    triage_provenance_json         jsonb,
    resolved_triage_pin_id         uuid,
    explicitly_excluded_by_steward boolean     NOT NULL DEFAULT false,
    uploaded_by_oid                uuid        NOT NULL,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_sij_status CHECK (status IN (
        'AWAITING_CLIENT_UPLOAD', 'DEDUP_SKIPPED', 'RECEIVED_CLAIM_CHECK', 'ARRIVED_VERIFIED_W2',
        'QUARANTINED_HASH_MISMATCH', 'AIRLOCK_SANITIZING', 'REJECTED_CORRUPT_OR_SECURITY',
        'EXTRACTING_COORDINATES', 'TRIAGING_AUTHORITY', 'AWAITING_STEWARD_TRIAGE',
        'TRIAGE_VERIFIED_AWAITING_BATCH_BARRIER', 'COMMITTED_REGIME_1', 'DEAD_LETTER_STEWARD_ALERT')),
    CONSTRAINT chk_sij_artifact_class CHECK (artifact_class IN
        ('CATALOG_OR_IOM_PDF', 'QA_STATUTORY_CERT_PDF', 'CORPORATE_OUTPUT_TEMPLATE', 'NORMATIVE_STANDARD_SEED')),
    CONSTRAINT chk_sij_door_kind CHECK (door_kind IN
        ('D1_WEB_WORKBENCH_DROP', 'D2_CLI_AUTHENTICATED_SEEDER', 'D3_EXTERNAL_CONNECTOR_DISCOVERY')),
    CONSTRAINT chk_sij_upload_lane CHECK (upload_lane IN ('NONE', 'H1A_GATEWAY_MULTIPART', 'H1B_PRESIGNED_BLOB_SAS')),
    CONSTRAINT chk_sij_reextract_mode CHECK (reextract_mode IN
        ('NONE_SKIP_DUPLICATE', 'RENORMALIZE_FROM_RAW_CACHE', 'UPGRADE_ENGINE_DELIBERATE')),
    -- 064 blob-URI closure (contracts.py:1119), DUAL_LANE shape
    CONSTRAINT chk_sij_quarantine_blob_uri_canonical CHECK (
        quarantine_blob_uri IS NULL OR (
            char_length(quarantine_blob_uri) <= 254
            AND quarantine_blob_uri ~ '^[!-~]+$'
            AND strpos(quarantine_blob_uri, '..') = 0
            AND strpos(quarantine_blob_uri, chr(92)) = 0
            AND quarantine_blob_uri !~* '(holdout|blind_holdout|unpaired)'
            AND quarantine_blob_uri ~ '^blob://(supply-airlock-quarantine|supply-sources-sanitized)/(staging/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+|[0-9a-f]{64})$'
            AND CASE
                    WHEN split_part(quarantine_blob_uri, '/', 4) = 'staging'
                        THEN split_part(quarantine_blob_uri, '/', 5) = tenant_id::text
                    WHEN split_part(quarantine_blob_uri, '/', 4) ~ '^[0-9a-f]{64}$' THEN true
                    ELSE split_part(quarantine_blob_uri, '/', 4) = tenant_id::text
                END
        ))
);
-- queue scans (FOR UPDATE SKIP LOCKED ordered by priority DESC, created_at_utc)
CREATE INDEX IF NOT EXISTS ix_supply_ingestion_jobs_queue
    ON public.supply_ingestion_jobs (tenant_id, status, priority DESC, created_at_utc);
CREATE INDEX IF NOT EXISTS ix_supply_ingestion_jobs_batch_item
    ON public.supply_ingestion_jobs (tenant_id, batch_id, item_index);
CREATE INDEX IF NOT EXISTS ix_supply_ingestion_jobs_artifact_seq
    ON public.supply_ingestion_jobs (tenant_id, artifact_id, progress_seq DESC);
CREATE INDEX IF NOT EXISTS ix_supply_ingestion_jobs_claimed_sha
    ON public.supply_ingestion_jobs (tenant_id, client_claimed_sha256);

-- ---------------------------------------------------------------------------
-- supply_upload_sessions  (H1-B presigned SAS sessions)
-- evidence: src/adapters/driven/catalog_ingestion/pg_catalog_ingestion_repository.py:897
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_upload_sessions (
    upload_id             uuid        PRIMARY KEY,
    batch_id              uuid        NOT NULL,
    tenant_id             uuid        NOT NULL,
    actor_oid             uuid        NOT NULL,
    door_kind             text        NOT NULL,
    artifact_class        text        NOT NULL,
    original_filename     text        NOT NULL,
    relative_path         text        NOT NULL,
    declared_mime_type    text        NOT NULL,
    declared_byte_size    bigint      NOT NULL,
    client_claimed_sha256 char(64)    NOT NULL,
    upload_lane           text        NOT NULL DEFAULT 'H1B_PRESIGNED_BLOB_SAS',
    staging_blob_path     text        NOT NULL,
    session_status        text        NOT NULL DEFAULT 'SAS_ISSUED',
    sas_expires_at_utc    timestamptz NOT NULL,
    enqueued_job_id       uuid,
    created_at_utc        timestamptz NOT NULL DEFAULT now(),
    committed_at_utc      timestamptz,
    CONSTRAINT chk_sus_door_kind CHECK (door_kind IN
        ('D1_WEB_WORKBENCH_DROP', 'D2_CLI_AUTHENTICATED_SEEDER', 'D3_EXTERNAL_CONNECTOR_DISCOVERY')),
    CONSTRAINT chk_sus_upload_lane CHECK (upload_lane IN ('NONE', 'H1A_GATEWAY_MULTIPART', 'H1B_PRESIGNED_BLOB_SAS'))
);
CREATE INDEX IF NOT EXISTS ix_supply_upload_sessions_actor_status
    ON public.supply_upload_sessions (tenant_id, actor_oid, session_status);
CREATE INDEX IF NOT EXISTS ix_supply_upload_sessions_batch_status
    ON public.supply_upload_sessions (tenant_id, batch_id, session_status);

-- ---------------------------------------------------------------------------
-- supply_page_extraction_cache  (content-addressed unit_sha256 cache, tier 1)
-- evidence: src/adapters/driven/catalog_ingestion/pg_optical_extraction_repository.py:383
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_page_extraction_cache (
    tenant_id              uuid        NOT NULL,
    unit_sha256            char(64)    NOT NULL,
    engine_fingerprint     text        NOT NULL,
    normalizer_version     integer     NOT NULL,
    -- "engine|norm-vN" label compared with supply_source_artifacts.active_extractor_version
    -- (ingestion_drain_handlers.py:849, pg_cohort_barrier_repository.py:103); never inserted by code
    extractor_version      text        GENERATED ALWAYS AS
                               (engine_fingerprint || '|norm-v' || normalizer_version::text) STORED,
    unit_kind              text        NOT NULL DEFAULT 'PDF_PAGE_300DPI',
    png_blob_uri           text,
    raw_engine_blob_uri    text        NOT NULL,
    anchors_blob_uri       text        NOT NULL,
    structural_digest_json jsonb       NOT NULL DEFAULT '{}'::jsonb,
    anchor_count           integer     NOT NULL DEFAULT 0,
    optical_conf_bps       integer     NOT NULL DEFAULT 10000,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_page_extraction_cache
        PRIMARY KEY (tenant_id, unit_sha256, engine_fingerprint, normalizer_version),
    -- 064 blob-URI closure (contracts.py:1120-1122), TENANT_SEG4_STRICT on supply-extraction-cache
    CONSTRAINT chk_spec_png_blob_uri_canonical CHECK (
        png_blob_uri IS NULL OR (
            char_length(png_blob_uri) <= 254
            AND png_blob_uri ~ '^[!-~]+$'
            AND strpos(png_blob_uri, '..') = 0
            AND strpos(png_blob_uri, chr(92)) = 0
            AND png_blob_uri !~* '(holdout|blind_holdout|unpaired)'
            AND png_blob_uri ~ '^blob://supply-extraction-cache/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
            AND split_part(png_blob_uri, '/', 4) = tenant_id::text
        )),
    CONSTRAINT chk_spec_raw_engine_blob_uri_canonical CHECK (
        char_length(raw_engine_blob_uri) <= 254
        AND raw_engine_blob_uri ~ '^[!-~]+$'
        AND strpos(raw_engine_blob_uri, '..') = 0
        AND strpos(raw_engine_blob_uri, chr(92)) = 0
        AND raw_engine_blob_uri !~* '(holdout|blind_holdout|unpaired)'
        AND raw_engine_blob_uri ~ '^blob://supply-extraction-cache/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
        AND split_part(raw_engine_blob_uri, '/', 4) = tenant_id::text
    ),
    CONSTRAINT chk_spec_anchors_blob_uri_canonical CHECK (
        char_length(anchors_blob_uri) <= 254
        AND anchors_blob_uri ~ '^[!-~]+$'
        AND strpos(anchors_blob_uri, '..') = 0
        AND strpos(anchors_blob_uri, chr(92)) = 0
        AND anchors_blob_uri !~* '(holdout|blind_holdout|unpaired)'
        AND anchors_blob_uri ~ '^blob://supply-extraction-cache/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
        AND split_part(anchors_blob_uri, '/', 4) = tenant_id::text
    )
);

-- ---------------------------------------------------------------------------
-- supply_artifact_unit_refs  (artifact page -> unit_sha256, per extraction_gen, tier 2)
-- evidence: src/adapters/driven/catalog_ingestion/pg_optical_extraction_repository.py:417
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_artifact_unit_refs (
    tenant_id                 uuid        NOT NULL,
    artifact_id               uuid        NOT NULL,
    extraction_gen            smallint    NOT NULL,
    unit_index                smallint    NOT NULL,
    unit_sha256               char(64)    NOT NULL,
    is_active_ref             boolean     NOT NULL DEFAULT true,
    optical_signal_flags_json jsonb       DEFAULT '{}'::jsonb,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_artifact_unit_refs PRIMARY KEY (tenant_id, artifact_id, extraction_gen, unit_index)
);
CREATE INDEX IF NOT EXISTS ix_supply_artifact_unit_refs_sha
    ON public.supply_artifact_unit_refs (tenant_id, unit_sha256);

-- ---------------------------------------------------------------------------
-- supply_coordinate_anchors  (lexorank-ordered page blocks; upserted + soft-deactivated, not WORM)
-- evidence: src/adapters/driven/catalog_ingestion/pg_optical_extraction_repository.py:465
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_coordinate_anchors (
    anchor_id        uuid        PRIMARY KEY,
    tenant_id        uuid        NOT NULL,
    artifact_id      uuid        NOT NULL,
    extraction_gen   smallint    NOT NULL,
    unit_index       smallint    NOT NULL,
    unit_sha256      char(64)    NOT NULL,
    block_lexorank   text        COLLATE "C" NOT NULL,
    anchor_kind      text        NOT NULL,
    x0_bps           integer,
    y0_bps           integer,
    x1_bps           integer,
    y1_bps           integer,
    optical_conf_bps integer     NOT NULL DEFAULT 10000,
    coord_payload    jsonb       NOT NULL DEFAULT '{}'::jsonb,
    is_active_anchor boolean     NOT NULL DEFAULT true,
    created_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_coordinate_anchors_slot
        UNIQUE (tenant_id, artifact_id, extraction_gen, unit_index, block_lexorank),
    CONSTRAINT chk_sca_anchor_kind CHECK (anchor_kind IN
        ('PDF_ORDERING_BOX', 'PDF_SPEC_TABLE', 'PDF_FIGURE_CALLOUT', 'PDF_PROSE_BLOCK'))
);

-- ---------------------------------------------------------------------------
-- supply_source_slices  (Stage W5 triage output; unit_start/unit_end derived from unit_indices)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:1358
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_source_slices (
    slice_id              uuid        PRIMARY KEY,
    tenant_id             uuid        NOT NULL,
    artifact_id           uuid        NOT NULL,
    extraction_gen        smallint    NOT NULL,
    target_family_code    text        NOT NULL,
    variant_partition_key text        NOT NULL,
    slice_role            text        NOT NULL,
    slice_topology        text        NOT NULL,
    unit_indices          smallint[]  NOT NULL,
    -- returned by INSERT ... RETURNING but never inserted: derived from unit_indices
    unit_start            smallint    GENERATED ALWAYS AS (unit_indices[1]) STORED,
    unit_end              smallint    GENERATED ALWAYS AS (unit_indices[array_upper(unit_indices, 1)]) STORED,
    family_selector_hint  text,
    market_scope_tags     text[]      NOT NULL DEFAULT '{}'::text[],
    slice_status          text        NOT NULL DEFAULT 'ACTIVE',
    authority_matrix_json jsonb       NOT NULL DEFAULT '{}'::jsonb,
    triage_confidence_bps integer,
    manifest_blob_uri     text,
    created_at_utc        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_source_slices_identity
        UNIQUE (tenant_id, artifact_id, extraction_gen, target_family_code, variant_partition_key, slice_role),
    CONSTRAINT chk_sss_slice_role CHECK (slice_role IN (
        'C1_GENERATIVE_MASTER', 'C1_SUMMARY_COMPANION', 'C2_EXTENSION_SUPPLEMENT', 'C3_PARTNER_OEM_MASTER',
        'C4_MARKET_COMPENDIUM', 'S1_2_IOM_MANUAL', 'S1_3_SIZING_WORKBOOK', 'S1_4_ERP_MASTER', 'S1_5_CAD_GA',
        'S1_6_STATUTORY_CERT', 'S1_7_ECN_BULLETIN')),
    CONSTRAINT chk_sss_slice_topology CHECK (slice_topology IN
        ('FULL_ARTIFACT', 'CONTIGUOUS_RANGE', 'SPARSE_PAGE_SET', 'CO_PRINTED_SHARED_PAGES')),
    CONSTRAINT chk_sss_slice_status CHECK (slice_status IN
        ('ACTIVE', 'SUPERSEDED_BY_REVISION', 'EMERGENCY_SAFETY_REVOKED')),
    CONSTRAINT chk_sss_market_scope_tags CHECK (market_scope_tags <@
        ARRAY['GLOBAL_ALL', 'DOMESTIC_HOME', 'OVERSEAS_EXPORT', 'PARTNER_CHANNEL']::text[]),
    -- 064 blob-URI closure (contracts.py:1123), TENANT_SEG4_STRICT on supply-sources-sanitized
    CONSTRAINT chk_sss_manifest_blob_uri_canonical CHECK (
        manifest_blob_uri IS NULL OR (
            char_length(manifest_blob_uri) <= 254
            AND manifest_blob_uri ~ '^[!-~]+$'
            AND strpos(manifest_blob_uri, '..') = 0
            AND strpos(manifest_blob_uri, chr(92)) = 0
            AND manifest_blob_uri !~* '(holdout|blind_holdout|unpaired)'
            AND manifest_blob_uri ~ '^blob://supply-sources-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^[:space:]]+$'
            AND split_part(manifest_blob_uri, '/', 4) = tenant_id::text
        ))
);
CREATE INDEX IF NOT EXISTS ix_supply_source_slices_artifact_status
    ON public.supply_source_slices (tenant_id, artifact_id, slice_status);
CREATE INDEX IF NOT EXISTS ix_supply_source_slices_status_family
    ON public.supply_source_slices (tenant_id, slice_status, target_family_code);

-- ---------------------------------------------------------------------------
-- supply_family_revision_heads  (per-family OCC epoch)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:1420
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_family_revision_heads (
    tenant_id          uuid        NOT NULL,
    target_family_code text        NOT NULL,
    family_epoch       integer     NOT NULL DEFAULT 1,
    last_artifact_id   uuid,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    updated_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_family_revision_heads PRIMARY KEY (tenant_id, target_family_code)
);

-- ---------------------------------------------------------------------------
-- supply_steward_triage_pins  (notarised steward triage decisions; insert-only in code)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:1719
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_steward_triage_pins (
    triage_pin_id        uuid        PRIMARY KEY,
    tenant_id            uuid        NOT NULL,
    job_id               uuid        NOT NULL,
    artifact_id          uuid        NOT NULL,
    steward_oid          uuid        NOT NULL,
    steward_display      text        NOT NULL,
    roles_exercised      text[]      NOT NULL DEFAULT '{}'::text[],
    resolution_kind      text        NOT NULL,
    pin_payload_jcs_json jsonb       NOT NULL,
    pin_jcs_sha256       char(64)    NOT NULL,
    notary_key_id        text        NOT NULL,
    ed25519_sig_hex      char(128)   NOT NULL,
    pinned_at_utc        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_supply_steward_triage_pins_artifact
    ON public.supply_steward_triage_pins (tenant_id, artifact_id, pinned_at_utc DESC);

-- ---------------------------------------------------------------------------
-- supply_batch_manifest_pins  (notarised cohort manifest per batch; insert-only in code)
-- evidence: src/adapters/driven/catalog_ingestion/pg_cohort_barrier_repository.py:1048
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_batch_manifest_pins (
    manifest_pin_id     uuid        PRIMARY KEY,
    tenant_id           uuid        NOT NULL,
    batch_id            uuid        NOT NULL,
    steward_oid         uuid        NOT NULL,
    steward_display     text        NOT NULL,
    committed_job_count integer     NOT NULL DEFAULT 0,
    excluded_job_count  integer     NOT NULL DEFAULT 0,
    manifest_jcs_json   jsonb       NOT NULL,
    manifest_jcs_sha256 char(64)    NOT NULL,
    notary_key_id       text        NOT NULL,
    ed25519_sig_hex     char(128)   NOT NULL,
    ratified_at_utc     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_supply_batch_manifest_pins_batch
    ON public.supply_batch_manifest_pins (tenant_id, batch_id, ratified_at_utc DESC);

-- ---------------------------------------------------------------------------
-- supply_triage_reanalysis_runs  (062; fenced SKIP LOCKED queue)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:690
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_triage_reanalysis_runs (
    reanalysis_run_id           uuid        PRIMARY KEY,
    tenant_id                   uuid        NOT NULL,
    scope                       text        NOT NULL,
    job_kind                    text        NOT NULL,
    batch_id                    uuid,
    target_artifact_ids         uuid[]      NOT NULL DEFAULT '{}'::uuid[],
    expected_family_epochs_json jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status                      text        NOT NULL DEFAULT 'QUEUED',
    non_destructive_diff_only   boolean     NOT NULL DEFAULT true,
    requested_by_oid            uuid        NOT NULL,
    w3c_traceparent             text,
    committed_wal_lsn           pg_lsn,
    lease_owner                 text,
    lease_token                 bigint      NOT NULL DEFAULT 0,
    lease_expires_at            timestamptz,
    attempt_count               integer     NOT NULL DEFAULT 0,
    max_attempts                integer     NOT NULL DEFAULT 3,
    failure_code                text,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    updated_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_strr_scope CHECK (scope IN ('NEW_UPLOADS_ONLY', 'RETRIAGE_EXISTING_CATALOG', 'TARGETED_ARTIFACTS')),
    CONSTRAINT chk_strr_job_kind CHECK (job_kind IN ('CORPUS_TRIAGE_REANALYZE', 'SINGLE_FAMILY_GUILD_REANALYZE')),
    CONSTRAINT chk_strr_status CHECK (status IN
        ('QUEUED', 'CLAIMED', 'COMPLETED', 'FAILED', 'COMMITTED_BY_STEWARD', 'DISMISSED_BY_STEWARD'))
);
CREATE INDEX IF NOT EXISTS ix_supply_triage_reanalysis_runs_queue
    ON public.supply_triage_reanalysis_runs (tenant_id, job_kind, status, created_at_utc);

-- ---------------------------------------------------------------------------
-- supply_triage_reanalysis_candidates  (062; non-destructive diff rows)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:844
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_triage_reanalysis_candidates (
    candidate_id          uuid        PRIMARY KEY,
    tenant_id             uuid        NOT NULL,
    reanalysis_run_id     uuid        NOT NULL,
    artifact_id           uuid        NOT NULL,
    disposition           text        NOT NULL,
    family_code           text        NOT NULL,
    variant_partition_key text        NOT NULL,
    before_role           text,
    after_role            text,
    before_units          smallint[]  NOT NULL DEFAULT '{}'::smallint[],
    after_units           smallint[]  NOT NULL DEFAULT '{}'::smallint[],
    before_display_title  text,
    after_display_title   text,
    before_confidence_bps integer,
    after_confidence_bps  integer     NOT NULL,
    inline_proposal_json  jsonb,
    proposal_blob_uri     text,
    summary_note          text,
    created_at_utc        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_strc_disposition CHECK (disposition IN (
        'UNCHANGED', 'SLICE_ADDED', 'SLICE_REMOVED', 'SLICE_MODIFIED',
        'IDENTITY_OR_PREFIX_CHANGED', 'QUARANTINED_CANDIDATE'))
);
CREATE INDEX IF NOT EXISTS ix_supply_triage_reanalysis_candidates_run
    ON public.supply_triage_reanalysis_candidates (tenant_id, reanalysis_run_id);

-- ---------------------------------------------------------------------------
-- supply_advisory_audit_events  (064; append-only advisory audit)
-- evidence: src/adapters/driven/catalog_ingestion/pg_corpus_triage_repository.py:2531
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_advisory_audit_events (
    advisory_event_id        uuid        NOT NULL,
    tenant_id                uuid        NOT NULL,
    actor_entra_oid          uuid        NOT NULL,
    actor_role               text        NOT NULL,
    advisory_mode            text        NOT NULL,
    family_code              text        NOT NULL,
    expected_family_epoch    integer     NOT NULL DEFAULT 0,
    grounding_status         text        NOT NULL,
    quota_pool               text        NOT NULL,
    plane_quota_pool_code    text        NOT NULL,
    model_slot_used          text        NOT NULL,
    critic_slot_used         text,
    citation_count           integer     NOT NULL DEFAULT 0,
    normative_citation_count integer     NOT NULL DEFAULT 0,
    citations_json           jsonb       NOT NULL DEFAULT '[]'::jsonb,
    prompt_tokens            integer     NOT NULL DEFAULT 0,
    completion_tokens        integer     NOT NULL DEFAULT 0,
    question_sha256          char(64)    NOT NULL,
    response_jcs_sha256      char(64)    NOT NULL,
    zero_auto_write_attested boolean     NOT NULL DEFAULT true,
    w3c_traceparent          text,
    committed_wal_lsn        pg_lsn      NOT NULL DEFAULT pg_current_wal_lsn(),
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_advisory_audit_events PRIMARY KEY (tenant_id, advisory_event_id)
);

-- ---------------------------------------------------------------------------
-- supply_connector_sync_cursors  (Door D3 connectors, 006)
-- evidence: src/adapters/driven/catalog_ingestion/pg_source_discovery_repository.py:198
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_connector_sync_cursors (
    connector_id           uuid        PRIMARY KEY,
    tenant_id              uuid        NOT NULL,
    connector_kind         text        NOT NULL,
    connector_display_name text        NOT NULL,
    remote_scope_locator   text        NOT NULL,
    default_artifact_class text        NOT NULL DEFAULT 'CATALOG_OR_IOM_PDF',
    delta_cursor_token     text,
    is_enabled             boolean     NOT NULL DEFAULT true,
    last_polled_at_utc     timestamptz,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    updated_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_connector_sync_cursors_scope UNIQUE (tenant_id, connector_kind, remote_scope_locator),
    CONSTRAINT chk_scsc_connector_kind CHECK (connector_kind IN
        ('SHAREPOINT_GRAPH_SITE_DRIVE', 'AZURE_BLOB_DROP_ZONE_PREFIX')),
    CONSTRAINT chk_scsc_default_artifact_class CHECK (default_artifact_class IN
        ('CATALOG_OR_IOM_PDF', 'QA_STATUTORY_CERT_PDF', 'CORPORATE_OUTPUT_TEMPLATE', 'NORMATIVE_STANDARD_SEED'))
);

-- ---------------------------------------------------------------------------
-- supply_discovered_external_candidates  (Door D3 staging tray, 006)
-- evidence: src/adapters/driven/catalog_ingestion/pg_source_discovery_repository.py:311
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_discovered_external_candidates (
    candidate_id               uuid        PRIMARY KEY,
    tenant_id                  uuid        NOT NULL,
    connector_id               uuid        NOT NULL,
    remote_item_id             text        NOT NULL,
    remote_version_fingerprint text        NOT NULL,
    relative_folder_path       text        NOT NULL,
    original_filename          text        NOT NULL,
    declared_byte_size         bigint      NOT NULL,
    remote_last_modified_utc   timestamptz NOT NULL,
    artifact_class             text        NOT NULL,
    stability_state            text        NOT NULL,
    admitted_by_entra_oid      uuid,
    admitted_job_id            uuid,
    dismissed_by_entra_oid     uuid,
    dismiss_reason             text,
    discovered_at_utc          timestamptz NOT NULL DEFAULT now(),
    updated_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_discovered_external_candidates_version
        UNIQUE (tenant_id, connector_id, remote_item_id, remote_version_fingerprint),
    CONSTRAINT chk_sdec_artifact_class CHECK (artifact_class IN
        ('CATALOG_OR_IOM_PDF', 'QA_STATUTORY_CERT_PDF', 'CORPORATE_OUTPUT_TEMPLATE', 'NORMATIVE_STANDARD_SEED')),
    CONSTRAINT chk_sdec_stability_state CHECK (stability_state IN (
        'IGNORED_OS_OR_TEMP_LOCK', 'COOLING_DOWN_ACTIVE_EDIT', 'FLAGGED_DRAFT_UNCHECKED',
        'READY_FOR_STEWARD_ADMIT', 'ADMITTED_TO_STAGE_W1', 'DISMISSED_BY_STEWARD'))
);
CREATE INDEX IF NOT EXISTS ix_supply_discovered_external_candidates_state
    ON public.supply_discovered_external_candidates (tenant_id, stability_state);

-- ---------------------------------------------------------------------------
-- supply_optical_policy_profiles  (051/060; read-only in code, seeded by ops; empty => code fallback)
-- evidence: src/adapters/driven/catalog_ingestion/pg_optical_extraction_repository.py:75
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_optical_policy_profiles (
    tenant_id                              uuid        NOT NULL,
    policy_version                         integer     NOT NULL,
    is_active                              boolean     NOT NULL DEFAULT true,
    batch_cap_micro_inr                    bigint      NOT NULL,
    subbatch_pages_count                   integer     NOT NULL,
    lease_ttl_seconds                      integer     NOT NULL,
    cli_instant_drain_max_jobs             integer     NOT NULL,
    cli_instant_drain_max_rounds           integer     NOT NULL,
    studio_eager_sidecar_hydrate_max_pages integer     NOT NULL,
    standard_raster_dpi                    integer     NOT NULL,
    skew_poly_threshold_bps                integer     NOT NULL,
    span_angle_poly_threshold_cdeg         integer     NOT NULL,
    default_roi_padding_bps                integer     NOT NULL,
    numeric_effective_dpi_amber_floor      integer     NOT NULL,
    amber_conflict_conf_cap_bps            integer     NOT NULL,
    word_conf_high_floor_bps               integer     NOT NULL,
    min_non_ws_chars_signal1               integer     NOT NULL,
    gibberish_threshold_bps                integer     NOT NULL,
    latin_ext_threshold_bps                integer     NOT NULL,
    min_ascii_vowel_bps                    integer     NOT NULL,
    max_safe_consonant_run                 integer     NOT NULL,
    line_min_alpha_for_vowel_check         integer     NOT NULL,
    hybrid_line_bad_ratio_bps              integer     NOT NULL,
    hybrid_line_min_vowel_bps              integer     NOT NULL,
    vector_grid_snap_tol_bps               integer     NOT NULL,
    ray_angle_cluster_cdeg                 integer     NOT NULL,
    ray_perp_tol_bps                       integer     NOT NULL,
    ray_short_syllable_gap_bps             integer     NOT NULL,
    band_perp_merge_tol_bps                integer     NOT NULL,
    table_caption_max_gap_bps              integer     NOT NULL,
    borderless_kv_min_rows                 integer     NOT NULL,
    spanning_banner_min_width_bps          integer     NOT NULL,
    column_band_width_bps                  integer     NOT NULL,
    default_table_conf_bps                 integer     NOT NULL,
    default_kv_conf_bps                    integer     NOT NULL,
    default_prose_conf_bps                 integer     NOT NULL,
    default_callout_conf_bps               integer     NOT NULL,
    created_at_utc                         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_optical_policy_profiles PRIMARY KEY (tenant_id, policy_version)
);

-- ---------------------------------------------------------------------------
-- supply_optical_lexical_rules  (051/060; read-only in code)
-- evidence: src/adapters/driven/catalog_ingestion/pg_optical_extraction_repository.py:102
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.supply_optical_lexical_rules (
    tenant_id      uuid        NOT NULL,
    policy_version integer     NOT NULL,
    rule_category  text        NOT NULL,
    rule_key       text        NOT NULL,
    rule_value     text        NOT NULL,
    sort_order     integer     NOT NULL DEFAULT 0,
    is_enabled     boolean     NOT NULL DEFAULT true,
    created_at_utc timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_optical_lexical_rules PRIMARY KEY (tenant_id, policy_version, rule_category, rule_key)
);

-- ---------------------------------------------------------------------------
-- platform_job_batches  (generic fenced job queue, batch header)
-- evidence: src/adapters/driven/queue/pg_fenced_job_queue_adapter.py:132
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.platform_job_batches (
    batch_id           uuid        PRIMARY KEY,
    tenant_id          uuid        NOT NULL,
    created_by_oid     uuid        NOT NULL,
    created_by_display text        NOT NULL,
    batch_kind         text        NOT NULL,
    batch_label        text        NOT NULL,
    total_jobs         integer     NOT NULL DEFAULT 0,
    execution_mode     text        NOT NULL,
    w3c_traceparent    text,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_pjb_execution_mode CHECK (execution_mode IN ('KEDA_ACA_JOB', 'INSTANT_DRAIN'))
);
CREATE INDEX IF NOT EXISTS ix_platform_job_batches_tenant_created
    ON public.platform_job_batches (tenant_id, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- platform_fenced_jobs  (generic fenced SKIP LOCKED queue)
-- evidence: src/adapters/driven/queue/pg_fenced_job_queue_adapter.py:155
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.platform_fenced_jobs (
    job_id              uuid        PRIMARY KEY,
    batch_id            uuid        NOT NULL,
    tenant_id           uuid        NOT NULL,
    item_index          integer     NOT NULL,
    item_label          text        NOT NULL,
    source_kind         text        NOT NULL,
    file_sha256         char(64)    NOT NULL,
    claim_check_uri     text,
    status              text        NOT NULL DEFAULT 'QUEUED',
    priority            integer     NOT NULL DEFAULT 0,
    lease_owner         text,
    lease_token         bigint      NOT NULL DEFAULT 0,
    lease_expires_at    timestamptz,
    step_started_at     timestamptz,
    last_progress_at    timestamptz,
    attempt_count       integer     NOT NULL DEFAULT 0,
    max_attempts        integer     NOT NULL DEFAULT 3,
    completed_units     integer     NOT NULL DEFAULT 0,
    total_units         integer     NOT NULL DEFAULT 1,
    progress_seq        bigint      NOT NULL,  -- filled by trg_platform_fenced_jobs_progress_seq
    w3c_traceparent     text,
    result_summary_json jsonb       NOT NULL DEFAULT '{}'::jsonb,
    simulated_behavior  text        NOT NULL DEFAULT 'NORMAL',
    last_error_code     text,
    created_at_utc      timestamptz NOT NULL DEFAULT now(),
    updated_at_utc      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_pfj_status CHECK (status IN
        ('QUEUED', 'LEASED_RUNNING', 'SUCCEEDED', 'AWAITING_STEWARD_TRIAGE', 'DEAD_LETTER_STEWARD_ALERT')),
    CONSTRAINT chk_pfj_simulated_behavior CHECK (simulated_behavior IN
        ('NORMAL', 'TRANSIENT_FAIL_ONCE', 'POISON_FAIL_ALWAYS'))
);
CREATE INDEX IF NOT EXISTS ix_platform_fenced_jobs_queue
    ON public.platform_fenced_jobs (tenant_id, status, priority DESC, created_at_utc, item_index);
CREATE INDEX IF NOT EXISTS ix_platform_fenced_jobs_batch_seq
    ON public.platform_fenced_jobs (tenant_id, batch_id, progress_seq);

-- ---------------------------------------------------------------------------
-- Table-local triggers: progress_seq on INSERT.
-- Every INSERT into these three tables omits progress_seq, yet the code reads it back
-- as int() (RETURNING / delta polls `progress_seq > %s`) and every UPDATE sets it from
-- nextval('supply_job_progress_seq'). The sequence itself is G-owned; plpgsql resolves
-- it at first execution, so this file loads without it.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_supply_ingestion_jobs_progress_seq() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.progress_seq IS NULL THEN
        NEW.progress_seq := nextval('public.supply_job_progress_seq');
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER trg_supply_ingestion_jobs_progress_seq
    BEFORE INSERT ON public.supply_ingestion_jobs
    FOR EACH ROW EXECUTE FUNCTION public.trg_supply_ingestion_jobs_progress_seq();

CREATE OR REPLACE FUNCTION public.trg_supply_upload_batches_progress_seq() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.progress_seq IS NULL THEN
        NEW.progress_seq := nextval('public.supply_job_progress_seq');
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER trg_supply_upload_batches_progress_seq
    BEFORE INSERT ON public.supply_upload_batches
    FOR EACH ROW EXECUTE FUNCTION public.trg_supply_upload_batches_progress_seq();

CREATE OR REPLACE FUNCTION public.trg_platform_fenced_jobs_progress_seq() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.progress_seq IS NULL THEN
        NEW.progress_seq := nextval('public.supply_job_progress_seq');
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER trg_platform_fenced_jobs_progress_seq
    BEFORE INSERT ON public.platform_fenced_jobs
    FOR EACH ROW EXECUTE FUNCTION public.trg_platform_fenced_jobs_progress_seq();


-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: platform, security, tenancy. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- Area F: platform, security & tenancy tables (reconstructed from code; migrations 001-071 lost).
-- Not created here on purpose:
--   schema_migrations       : created by src/adapters/driven/db/migrate.py:36 itself.
--   _qss35_hnsw_smoke       : CREATE TEMP TABLE ... ON COMMIT DROP smoke probe in migrate.py:386.
--   local_dead_letters,
--   synced_file_watermarks  : SQLite tables of the on-prem client (clients/platform_sync/platform_sync.py:484/498).

-- ---------------------------------------------------------------------------
-- Shared WORM trigger functions (names recorded in supply_sql_closure_contracts.py:307-309)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_forbid_worm_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    RAISE EXCEPTION 'WORM_APPEND_ONLY: % on %.% is forbidden', TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END
$$;

CREATE OR REPLACE FUNCTION public.trg_guard_notary_public_key_immutability()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF TG_OP <> 'UPDATE' THEN
        RAISE EXCEPTION 'NOTARY_KEY_WORM: % on notary_public_keys is forbidden', TG_OP
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF NEW.key_id IS DISTINCT FROM OLD.key_id
       OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
       OR NEW.algorithm IS DISTINCT FROM OLD.algorithm
       OR NEW.public_key_hex IS DISTINCT FROM OLD.public_key_hex
       OR NEW.key_role_scope IS DISTINCT FROM OLD.key_role_scope
       OR NEW.activated_at_utc IS DISTINCT FROM OLD.activated_at_utc THEN
        RAISE EXCEPTION 'NOTARY_KEY_IMMUTABLE: key material/identity of % cannot change', OLD.key_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF OLD.compromised_revoked_at_utc IS NOT NULL
       AND (NEW.compromised_revoked_at_utc IS DISTINCT FROM OLD.compromised_revoked_at_utc OR NEW.is_active) THEN
        RAISE EXCEPTION 'NOTARY_KEY_COMPROMISED_IS_TERMINAL: %', OLD.key_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF OLD.retired_at_utc IS NOT NULL AND NEW.retired_at_utc IS DISTINCT FROM OLD.retired_at_utc THEN
        RAISE EXCEPTION 'NOTARY_KEY_RETIREMENT_IS_TERMINAL: %', OLD.key_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END
$$;

-- ---------------------------------------------------------------------------
-- Tenancy & identity
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/state_store/postgres_entra_tid_resolver.py:53, pg_tenant_governance_repository.py:653 (rows inserted by public.onboard_tenant_record, area G)
CREATE TABLE IF NOT EXISTS public.tenants (
    tenant_id          uuid        NOT NULL,
    tenant_slug        text        NOT NULL,
    display_name       text        NOT NULL,
    is_active          boolean     NOT NULL DEFAULT true,
    primary_entra_tid  uuid,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tenants_pkey PRIMARY KEY (tenant_id),
    CONSTRAINT tenants_tenant_slug_key UNIQUE (tenant_slug)
);
CREATE INDEX IF NOT EXISTS ix_tenants_primary_entra_tid_active
    ON public.tenants (primary_entra_tid) WHERE is_active;

-- evidence: src/adapters/driven/security/pg_principal_and_posture_adapter.py:127, pg_user_access_governance_repository.py:209
CREATE TABLE IF NOT EXISTS public.users (
    tenant_id              uuid        NOT NULL,
    entra_oid              uuid        NOT NULL,
    entra_tid              uuid        NOT NULL,
    display_name_snapshot  text        NOT NULL,
    upn_snapshot           text        NOT NULL DEFAULT '',
    is_active              boolean     NOT NULL DEFAULT true,
    last_seen_at_utc       timestamptz NOT NULL DEFAULT now(),
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT users_pkey PRIMARY KEY (tenant_id, entra_oid)
);

-- evidence: src/adapters/driven/security/pg_principal_and_posture_adapter.py:166, pg_user_access_governance_repository.py:233
CREATE TABLE IF NOT EXISTS public.user_role_grants (
    grant_id        uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id       uuid        NOT NULL,
    entra_oid       uuid        NOT NULL,
    role_code       text        NOT NULL,
    granted_source  text        NOT NULL,
    synced_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT user_role_grants_pkey PRIMARY KEY (grant_id),
    CONSTRAINT uq_user_role_grants_tenant_oid_role UNIQUE (tenant_id, entra_oid, role_code),
    CONSTRAINT chk_user_role_grants_role_code CHECK (role_code IN (
        'QUOTATION_ENGINEER', 'CATALOG_STEWARD', 'SAFETY_APPROVER', 'FINOPS_ADMIN',
        'DEMAND_INGEST_DAEMON', 'SUPPLY_SYNC_DAEMON', 'PLATFORM_DIAGNOSTICS_DEV'))
);

-- evidence: src/adapters/driven/security/pg_user_access_governance_repository.py:514 (070.sql)
CREATE TABLE IF NOT EXISTS public.tenant_user_role_bindings (
    tenant_id               uuid        NOT NULL,
    entra_oid               uuid        NOT NULL,
    role_code               text        NOT NULL,
    binding_status          text        NOT NULL DEFAULT 'ACTIVE',
    grant_origin            text        NOT NULL,
    is_external_guest       boolean     NOT NULL DEFAULT false,
    guest_confirmed_by_oid  uuid,
    granted_by_oid          uuid        NOT NULL,
    countersigned_by_oid    uuid,
    proposal_id             uuid,
    grant_worm_event_id     uuid,
    revoke_worm_event_id    uuid,
    revoked_by_oid          uuid,
    revoke_reason           text,
    granted_at_utc          timestamptz NOT NULL DEFAULT now(),
    revoked_at_utc          timestamptz,
    committed_wal_lsn       pg_lsn,
    CONSTRAINT tenant_user_role_bindings_pkey PRIMARY KEY (tenant_id, entra_oid, role_code),
    CONSTRAINT chk_turb_binding_status CHECK (binding_status IN ('ACTIVE', 'REVOKED')),
    CONSTRAINT chk_turb_role_code CHECK (role_code IN (
        'QUOTATION_ENGINEER', 'CATALOG_STEWARD', 'SAFETY_APPROVER', 'FINOPS_ADMIN',
        'DEMAND_INGEST_DAEMON', 'SUPPLY_SYNC_DAEMON', 'PLATFORM_DIAGNOSTICS_DEV'))
);

-- evidence: src/adapters/driven/security/pg_user_access_governance_repository.py:674 (070.sql)
CREATE TABLE IF NOT EXISTS public.tenant_user_access_proposals (
    proposal_id                     uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                       uuid        NOT NULL,
    target_entra_oid                uuid        NOT NULL,
    target_display_name             text        NOT NULL,
    target_upn                      text        NOT NULL DEFAULT '',
    is_external_guest               boolean     NOT NULL DEFAULT false,
    guest_confirmed                 boolean     NOT NULL DEFAULT false,
    requested_role_code             text        NOT NULL,
    justification                   text        NOT NULL,
    proposer_entra_oid              uuid        NOT NULL,
    proposer_display_name           text        NOT NULL,
    proposer_auth_age_seconds       integer     NOT NULL,
    countersigner_entra_oid         uuid,
    countersigner_display_name      text,
    countersigner_auth_age_seconds  integer,
    proposal_status                 text        NOT NULL DEFAULT 'PENDING_COUNTERSIGN',
    propose_worm_event_id           uuid,
    ratify_worm_event_id            uuid,
    reject_reason                   text,
    expires_at_utc                  timestamptz NOT NULL,
    created_at_utc                  timestamptz NOT NULL DEFAULT now(),
    decided_at_utc                  timestamptz,
    committed_wal_lsn               pg_lsn,
    CONSTRAINT tenant_user_access_proposals_pkey PRIMARY KEY (proposal_id),
    CONSTRAINT chk_tuap_proposal_status CHECK (proposal_status IN ('PENDING_COUNTERSIGN', 'RATIFIED', 'REJECTED', 'EXPIRED')),
    CONSTRAINT chk_tuap_requested_role_code CHECK (requested_role_code IN (
        'QUOTATION_ENGINEER', 'CATALOG_STEWARD', 'SAFETY_APPROVER', 'FINOPS_ADMIN',
        'DEMAND_INGEST_DAEMON', 'SUPPLY_SYNC_DAEMON', 'PLATFORM_DIAGNOSTICS_DEV'))
);
CREATE INDEX IF NOT EXISTS ix_tuap_tenant_created
    ON public.tenant_user_access_proposals (tenant_id, created_at_utc DESC);

-- evidence: src/adapters/driven/security/pg_user_access_governance_repository.py:1021 (070.sql)
CREATE TABLE IF NOT EXISTS public.tenant_principal_revocation_fences (
    tenant_id                            uuid        NOT NULL,
    entra_oid                            uuid        NOT NULL,
    revoked_tokens_issued_at_or_before   timestamptz NOT NULL DEFAULT now(),
    is_suspended                         boolean     NOT NULL DEFAULT false,
    revoked_by_oid                       uuid        NOT NULL,
    reason_code                          text        NOT NULL,
    worm_event_id                        uuid,
    updated_at_utc                       timestamptz NOT NULL DEFAULT now(),
    committed_wal_lsn                    pg_lsn,
    CONSTRAINT tenant_principal_revocation_fences_pkey PRIMARY KEY (tenant_id, entra_oid)
);

-- evidence: src/adapters/driven/security/pg_token_revocation_repository.py:47
CREATE TABLE IF NOT EXISTS public.auth_revoked_jwt_tokens (
    token_jti_or_uti  text        NOT NULL,
    tenant_id         uuid        NOT NULL,
    revoked_by_oid    uuid        NOT NULL,
    expires_at_utc    timestamptz NOT NULL,
    revoked_at_utc    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT auth_revoked_jwt_tokens_pkey PRIMARY KEY (token_jti_or_uti),
    CONSTRAINT uq_auth_revoked_jwt_tokens_tenant_token UNIQUE (tenant_id, token_jti_or_uti)
);
-- purge scan: ORDER BY expires_at_utc ... FOR UPDATE SKIP LOCKED (pg_token_revocation_repository.py:114)
CREATE INDEX IF NOT EXISTS ix_auth_revoked_jwt_tokens_tenant_expiry
    ON public.auth_revoked_jwt_tokens (tenant_id, expires_at_utc);

-- ---------------------------------------------------------------------------
-- Notary keys & governance WORM ledger
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/security/pg_worm_notary_adapter.py:317, pg_tenant_governance_repository.py:2307 (+9 other idempotent registrars)
CREATE TABLE IF NOT EXISTS public.notary_public_keys (
    key_id                      text        NOT NULL,
    tenant_id                   uuid        NOT NULL,
    algorithm                   text        NOT NULL DEFAULT 'Ed25519',
    public_key_hex              text        NOT NULL,
    is_active                   boolean     NOT NULL DEFAULT true,
    activated_at_utc            timestamptz NOT NULL DEFAULT now(),
    retired_at_utc              timestamptz,
    compromised_revoked_at_utc  timestamptz,
    key_role_scope              text        NOT NULL DEFAULT 'WORKBENCH_GOVERNANCE',
    CONSTRAINT notary_public_keys_pkey PRIMARY KEY (key_id),
    CONSTRAINT uq_notary_public_keys_tenant_key UNIQUE (tenant_id, key_id),
    CONSTRAINT chk_notary_public_keys_algorithm CHECK (algorithm = 'Ed25519')
);
DROP TRIGGER IF EXISTS trg_notary_public_keys_immutability ON public.notary_public_keys;
CREATE TRIGGER trg_notary_public_keys_immutability
    BEFORE UPDATE OR DELETE ON public.notary_public_keys
    FOR EACH ROW EXECUTE FUNCTION public.trg_guard_notary_public_key_immutability();
DROP TRIGGER IF EXISTS trg_notary_public_keys_forbid_truncate ON public.notary_public_keys;
CREATE TRIGGER trg_notary_public_keys_forbid_truncate
    BEFORE TRUNCATE ON public.notary_public_keys
    FOR EACH STATEMENT EXECUTE FUNCTION public.trg_forbid_worm_mutation();

-- evidence: src/adapters/driven/security/pg_worm_notary_adapter.py:392 (only writer; event_type/auth_mode sets from worm_ledger.py:31, demand_canary_cutover_contracts.py:38)
CREATE TABLE IF NOT EXISTS public.supply_governance_worm_ledger (
    seq_id                  bigint      GENERATED BY DEFAULT AS IDENTITY,
    event_id                uuid        NOT NULL,
    tenant_id               uuid        NOT NULL,
    event_type              text        NOT NULL,
    file_sha256             text        NOT NULL,
    claim_check_uri         text,
    artifact_id             uuid,
    epoch_id                text,
    entra_tid               uuid        NOT NULL,
    entra_oid               uuid        NOT NULL,
    actor_display_snapshot  text        NOT NULL,
    roles_exercised         text[]      NOT NULL DEFAULT '{}',
    token_uti               text        NOT NULL,
    auth_mode               text        NOT NULL,
    reason_code             text        NOT NULL,
    decision_payload        jsonb       NOT NULL DEFAULT '{}'::jsonb,
    payload_jcs_sha256      text        NOT NULL,
    notary_key_id           text        NOT NULL,
    notary_ed25519_sig_hex  text        NOT NULL,
    prev_chain_sha256       text        NOT NULL,
    row_chain_sha256        text        NOT NULL,
    recorded_at             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_governance_worm_ledger_pkey PRIMARY KEY (event_id),
    CONSTRAINT uq_worm_ledger_seq_id UNIQUE (seq_id),
    CONSTRAINT uq_worm_ledger_tenant_event UNIQUE (tenant_id, event_id),
    -- DuplicateWormPrevChainForkError (pg_worm_notary_adapter.py:126): no fork / duplicate genesis per tenant
    CONSTRAINT uq_worm_ledger_tenant_prev_chain UNIQUE (tenant_id, prev_chain_sha256),
    CONSTRAINT chk_worm_ledger_auth_mode CHECK (auth_mode IN (
        'ENTRA_OIDC_V2', 'EPHEMERAL_OIDC_RS256', 'LOCAL_DEV_RS256_MOCK', 'WORKLOAD_IDENTITY_CANARY')),
    CONSTRAINT chk_worm_ledger_event_type CHECK (event_type IN (
        'GOVERNANCE_PIN_VERIFIED', 'PRE_EPOCH_CRYPTO_PURGE', 'EPOCH_WORM_SEALED', 'COMMERCIAL_SUPERSEDED',
        'EXPIRED_CERTIFICATE_BLOCKED', 'EMERGENCY_SAFETY_REVOKED', 'FINOPS_ENVELOPE_TOPUP',
        'SYNC_DAEMON_GOVERNANCE_CHANGE', 'ROUTING_ROSTER_POLICY_CHANGED', 'FINOPS_CASE_CAP_EXTENDED',
        'LANE2_RULE_OR_JOIN_ACTIVATED', 'STATUTORY_CERT_RATIFIED', 'STATUTORY_CERT_REVOKED',
        'SAFETY_RECALL_TRIGGERED', 'E0_BREAK_GLASS_SOLO_SEAL', 'SUPPLY_COMPILATION_BRAKE_MUTATED',
        'DEV_RAW_PROMPT_EXPOSURE_AUDIT', 'TRACE_DETAIL_LEVEL_CHANGED', 'USER_ACCESS_ROLE_PROPOSED',
        'USER_ACCESS_ROLE_GRANTED', 'USER_ACCESS_REVOKED', 'NORMATIVE_PACK_RELEASE_SEALED'))
);
-- chain-head lookup: WHERE tenant_id = %s ORDER BY seq_id DESC LIMIT 1 (under advisory lock)
CREATE INDEX IF NOT EXISTS ix_worm_ledger_tenant_seq
    ON public.supply_governance_worm_ledger (tenant_id, seq_id DESC);
DROP TRIGGER IF EXISTS trg_supply_governance_worm_ledger_forbid_mutation ON public.supply_governance_worm_ledger;
CREATE TRIGGER trg_supply_governance_worm_ledger_forbid_mutation
    BEFORE UPDATE OR DELETE ON public.supply_governance_worm_ledger
    FOR EACH ROW EXECUTE FUNCTION public.trg_forbid_worm_mutation();
DROP TRIGGER IF EXISTS trg_supply_governance_worm_ledger_forbid_truncate ON public.supply_governance_worm_ledger;
CREATE TRIGGER trg_supply_governance_worm_ledger_forbid_truncate
    BEFORE TRUNCATE ON public.supply_governance_worm_ledger
    FOR EACH STATEMENT EXECUTE FUNCTION public.trg_forbid_worm_mutation();

-- evidence: src/adapters/driven/security/pg_worm_notary_adapter.py:1038 ("append-only WORM read-audit writer"; CHECK rebuilt by migrations/072)
CREATE TABLE IF NOT EXISTS public.demand_read_audit_events (
    event_id                uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    actor_oid               uuid        NOT NULL,
    action_code             text        NOT NULL,
    quote_case_uuid         uuid,
    revision_label          text,
    resource_digest_sha256  text        NOT NULL,
    recorded_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT demand_read_audit_events_pkey PRIMARY KEY (event_id),
    CONSTRAINT chk_demand_read_audit_action_code CHECK (action_code = ANY (ARRAY[
        'BUYER_EVIDENCE_PAGE_READ', 'CALIBRATION_MAP_READ', 'CONTROL_ROOM_OVERVIEW_READ',
        'DEV_RAW_PROMPT_READ', 'OFFER_EXPORT_DOWNLOADED', 'PO_RECONCILIATION_RECORDED',
        'RECALL_RADAR_READ', 'REPLAY_AUDIT_VERIFIED', 'RFI_PACK_EXPORT_DOWNLOADED',
        'TURNAROUND_EXPORT_DOWNLOADED', 'UAT_OVERLAY_READ', 'UAT_RUNS_READ']::text[]))
);
DROP TRIGGER IF EXISTS trg_demand_read_audit_events_forbid_mutation ON public.demand_read_audit_events;
CREATE TRIGGER trg_demand_read_audit_events_forbid_mutation
    BEFORE UPDATE OR DELETE ON public.demand_read_audit_events
    FOR EACH ROW EXECUTE FUNCTION public.trg_forbid_worm_mutation();

-- ---------------------------------------------------------------------------
-- Platform sync daemons (067.sql)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:223
CREATE TABLE IF NOT EXISTS public.platform_sync_daemons (
    daemon_id                    uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                    uuid        NOT NULL,
    daemon_name                  text        NOT NULL,
    sync_mode                    text        NOT NULL,
    entra_app_client_id          uuid        NOT NULL,
    entra_service_principal_oid  uuid        NOT NULL,
    cert_thumbprint_sha256       text        NOT NULL,
    daemon_status                text        NOT NULL DEFAULT 'ACTIVE',
    hostname_snapshot            text,
    max_files_per_hour           integer     NOT NULL DEFAULT 500,
    last_heartbeat_at_utc        timestamptz,
    revoked_at_utc               timestamptz,
    created_by_oid               uuid,
    created_at_utc               timestamptz NOT NULL DEFAULT now(),
    updated_at_utc               timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT platform_sync_daemons_pkey PRIMARY KEY (daemon_id),
    CONSTRAINT uq_platform_sync_daemons_tenant_sp_mode UNIQUE (tenant_id, entra_service_principal_oid, sync_mode),
    CONSTRAINT chk_platform_sync_daemons_status CHECK (daemon_status IN ('ACTIVE', 'PAUSED', 'REVOKED')),
    CONSTRAINT chk_platform_sync_daemons_sync_mode CHECK (sync_mode IN ('DEMAND_INGEST', 'DEMAND_INTAKE', 'SUPPLY_SYNC'))
);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:350
CREATE TABLE IF NOT EXISTS public.sync_daemon_runs (
    run_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id            uuid        NOT NULL,
    daemon_id            uuid        NOT NULL,
    sync_mode            text        NOT NULL,
    status               text        NOT NULL,
    files_scanned        integer     NOT NULL DEFAULT 0,
    files_uploaded       integer     NOT NULL DEFAULT 0,
    files_deduped        integer     NOT NULL DEFAULT 0,
    files_dead_lettered  integer     NOT NULL DEFAULT 0,
    started_at_utc       timestamptz NOT NULL DEFAULT now(),
    finished_at_utc      timestamptz,
    CONSTRAINT sync_daemon_runs_pkey PRIMARY KEY (run_id)
);
CREATE INDEX IF NOT EXISTS ix_sync_daemon_runs_tenant_started
    ON public.sync_daemon_runs (tenant_id, started_at_utc DESC);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:433
CREATE TABLE IF NOT EXISTS public.sync_daemon_rate_buckets (
    tenant_id          uuid        NOT NULL,
    daemon_id          uuid        NOT NULL,
    sync_mode          text        NOT NULL,
    window_minute_utc  timestamptz NOT NULL,
    packets_count      integer     NOT NULL DEFAULT 0,
    CONSTRAINT sync_daemon_rate_buckets_pkey PRIMARY KEY (tenant_id, daemon_id, sync_mode, window_minute_utc)
);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:539
CREATE TABLE IF NOT EXISTS public.sync_daemon_dead_letters (
    dead_letter_id   uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id        uuid        NOT NULL,
    daemon_id        uuid        NOT NULL,
    sync_mode        text        NOT NULL,
    relative_path    text        NOT NULL,
    sha256_hex       text,
    reason_code      text        NOT NULL,
    detail_summary   text        NOT NULL,
    resolved_status  text        NOT NULL DEFAULT 'OPEN',
    resolved_at_utc  timestamptz,
    created_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT sync_daemon_dead_letters_pkey PRIMARY KEY (dead_letter_id),
    CONSTRAINT chk_sync_daemon_dead_letters_status CHECK (resolved_status IN ('OPEN', 'RETRIED', 'DISMISSED'))
);
CREATE INDEX IF NOT EXISTS ix_sync_daemon_dead_letters_open
    ON public.sync_daemon_dead_letters (tenant_id, created_at_utc DESC) WHERE resolved_status = 'OPEN';

-- ---------------------------------------------------------------------------
-- Queue routing, roster, Wall-4 budgets, per-case FinOps (067.sql)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:749
CREATE TABLE IF NOT EXISTS public.tenant_queue_routing_policy (
    tenant_id                    uuid        NOT NULL,
    wip_mode                     text        NOT NULL DEFAULT 'HYBRID_OPTION_C',
    default_engineer_wip_cap     integer     NOT NULL DEFAULT 8,
    soft_wip_warn_threshold      integer     NOT NULL DEFAULT 6,
    fast_lane_reserved_slots     integer     NOT NULL DEFAULT 1,
    anti_shedding_floor_minutes  integer     NOT NULL DEFAULT 360,
    high_complexity_threshold    integer     NOT NULL DEFAULT 50,
    anti_shedding_age_hours      integer     NOT NULL DEFAULT 6,
    updated_by_oid               uuid,
    updated_at_utc               timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tenant_queue_routing_policy_pkey PRIMARY KEY (tenant_id),
    CONSTRAINT chk_tqrp_wip_mode CHECK (wip_mode IN ('HYBRID_OPTION_C', 'STRICT_CAP', 'ADVISORY_ONLY'))
);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:836, pg_user_access_governance_repository.py:596
CREATE TABLE IF NOT EXISTS public.tenant_engineer_routing_roster (
    tenant_id           uuid        NOT NULL,
    entra_oid           uuid        NOT NULL,
    display_name        text        NOT NULL,
    seniority_tier      text        NOT NULL DEFAULT 'STANDARD',
    specialty_families  text[]      NOT NULL DEFAULT '{}',
    max_wip_override    integer,
    is_available        boolean     NOT NULL DEFAULT true,
    updated_at_utc      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tenant_engineer_routing_roster_pkey PRIMARY KEY (tenant_id, entra_oid)
);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:964
CREATE TABLE IF NOT EXISTS public.tenant_wall4_budget_partitions (
    tenant_id                             uuid        NOT NULL,
    preset_code                           text        NOT NULL DEFAULT 'BALANCED_60_30_10',
    demand_monthly_cap_micro_inr          bigint      NOT NULL,
    supply_delta_monthly_cap_micro_inr    bigint      NOT NULL,
    safety_reserve_monthly_cap_micro_inr  bigint      NOT NULL,
    uat_shadow_monthly_cap_micro_inr      bigint      NOT NULL,
    per_build_fuse_micro_inr              bigint      NOT NULL,
    updated_by_oid                        uuid,
    updated_at_utc                        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tenant_wall4_budget_partitions_pkey PRIMARY KEY (tenant_id)
);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:1075
CREATE TABLE IF NOT EXISTS public.demand_case_finops_extension_requests (
    request_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                uuid        NOT NULL,
    quote_case_uuid          uuid        NOT NULL,
    revision_label           text        NOT NULL DEFAULT 'R0',
    requested_cap_micro_inr  bigint      NOT NULL,
    requested_by_oid         uuid        NOT NULL,
    justification            text        NOT NULL,
    request_status           text        NOT NULL DEFAULT 'PENDING',
    decided_by_oid           uuid,
    decided_at_utc           timestamptz,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT demand_case_finops_extension_requests_pkey PRIMARY KEY (request_id)
);
CREATE INDEX IF NOT EXISTS ix_dcfer_tenant_case_created
    ON public.demand_case_finops_extension_requests (tenant_id, quote_case_uuid, created_at_utc DESC);

-- evidence: src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:1156
CREATE TABLE IF NOT EXISTS public.demand_case_finops_extensions (
    extension_id              uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    quote_case_uuid           uuid        NOT NULL,
    revision_label            text        NOT NULL DEFAULT 'R0',
    additional_cap_micro_inr  bigint      NOT NULL,
    approved_by_oid           uuid        NOT NULL,
    reason_code               text        NOT NULL,
    worm_event_id             uuid,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT demand_case_finops_extensions_pkey PRIMARY KEY (extension_id)
);
CREATE INDEX IF NOT EXISTS ix_dcfe_tenant_case_created
    ON public.demand_case_finops_extensions (tenant_id, quote_case_uuid, created_at_utc DESC);

-- ---------------------------------------------------------------------------
-- Supply FinOps envelopes & calibrations
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1734 (060.sql:438 named CHECK)
CREATE TABLE IF NOT EXISTS public.supply_finops_budget_envelopes (
    tenant_id               uuid        NOT NULL,
    envelope_kind           text        NOT NULL,
    cap_micro_inr           bigint      NOT NULL,
    soft_alert_bps          integer     NOT NULL DEFAULT 7000,
    serialize_throttle_bps  integer     NOT NULL DEFAULT 8500,
    updated_by_finops_oid   uuid,
    notary_ed25519_sig_hex  text,
    updated_at_utc          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_finops_budget_envelopes_pkey PRIMARY KEY (tenant_id, envelope_kind),
    CONSTRAINT chk_finops_envelope_sig_not_doubled_sha256 CHECK (
        notary_ed25519_sig_hex IS NULL
        OR length(notary_ed25519_sig_hex) <> 128
        OR substr(notary_ed25519_sig_hex, 1, 64) <> substr(notary_ed25519_sig_hex, 65, 64))
);

-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1834
CREATE TABLE IF NOT EXISTS public.supply_finops_invoice_calibrations (
    calibration_id                uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                     uuid        NOT NULL,
    billing_period_yyyymm         text        NOT NULL,
    calibration_source            text        NOT NULL,
    submeter_estimated_micro_inr  bigint      NOT NULL DEFAULT 0,
    billed_actual_micro_inr       bigint      NOT NULL DEFAULT 0,
    infra_rent_micro_inr          bigint      NOT NULL DEFAULT 0,
    calibration_drift_bps         integer     NOT NULL DEFAULT 0,
    calibrated_multiplier_bps     integer     NOT NULL DEFAULT 10000,
    synced_rate_card_ids          text[]      NOT NULL DEFAULT '{}',
    within_wall4_ceiling          boolean     NOT NULL DEFAULT true,
    calibration_jcs_sha256        text        NOT NULL,
    created_at_utc                timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_finops_invoice_calibrations_pkey PRIMARY KEY (calibration_id)
);

-- ---------------------------------------------------------------------------
-- Tenant Band-B policies, skills, verified formulas
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1118 (+6 other writers/readers)
CREATE TABLE IF NOT EXISTS public.supply_tenant_band_b_policies (
    policy_id             uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id             uuid        NOT NULL,
    policy_domain         text        NOT NULL,
    market_profile_scope  text        NOT NULL DEFAULT 'ALL_MARKETS',
    policy_revision       integer     NOT NULL DEFAULT 1,
    policy_payload_json   jsonb       NOT NULL DEFAULT '{}'::jsonb,
    policy_sha256         text        NOT NULL,
    updated_by_oid        uuid,
    updated_by_display    text        NOT NULL DEFAULT '',
    updated_at_utc        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_tenant_band_b_policies_pkey PRIMARY KEY (policy_id),
    CONSTRAINT uq_band_b_policies_tenant_domain_scope UNIQUE (tenant_id, policy_domain, market_profile_scope)
);

-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1230
CREATE TABLE IF NOT EXISTS public.supply_skill_playbooks (
    skill_id                   uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                  uuid        NOT NULL,
    skill_slug                 text        NOT NULL,
    display_title              text        NOT NULL,
    target_guild_cell          text        NOT NULL,
    applicable_family_codes    text[]      NOT NULL DEFAULT '{}',
    stage1_manifest_summary    text        NOT NULL,
    stage1_manifest_tokens     integer     NOT NULL,
    stage2_hoare_sop_markdown  text        NOT NULL,
    stage2_sop_tokens          integer     NOT NULL,
    allowed_capability_ports   text[]      NOT NULL DEFAULT '{}',
    guaranteed_output_slots    text[]      NOT NULL DEFAULT '{}',
    invoked_child_skill_slugs  text[]      NOT NULL DEFAULT '{}',
    max_reasoning_cycles       integer     NOT NULL,
    allow_live_self_mutation   boolean     NOT NULL DEFAULT false,
    provenance_anchor_ids      text[]      NOT NULL DEFAULT '{}',
    check_c11_passed           boolean     NOT NULL DEFAULT false,
    playbook_sha256            text        NOT NULL,
    created_by_oid             uuid,
    created_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_skill_playbooks_pkey PRIMARY KEY (skill_id),
    CONSTRAINT uq_supply_skill_playbooks_tenant_slug UNIQUE (tenant_id, skill_slug)
);

-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1282
CREATE TABLE IF NOT EXISTS public.supply_skill_reference_slices (
    ref_slice_id          uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id             uuid        NOT NULL,
    skill_id              uuid        NOT NULL,
    reference_rel_path    text        NOT NULL,
    slice_markdown        text        NOT NULL,
    slice_tokens          integer     NOT NULL,
    provenance_anchor_id  text,
    slice_sha256          text        NOT NULL,
    created_at_utc        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_skill_reference_slices_pkey PRIMARY KEY (ref_slice_id),
    CONSTRAINT uq_supply_skill_ref_slices_tenant_skill_path UNIQUE (tenant_id, skill_id, reference_rel_path)
);

-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1393
CREATE TABLE IF NOT EXISTS public.supply_verified_formula_expressions (
    formula_id                 uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                  uuid        NOT NULL,
    family_code                text        NOT NULL,
    formula_code               text        NOT NULL,
    display_label              text        NOT NULL,
    output_var_key             text        NOT NULL,
    output_unit_symbol         text        NOT NULL,
    output_si_exponents        smallint[]  NOT NULL DEFAULT '{0,0,0,0,0,0,0}',
    ast_depth                  integer     NOT NULL,
    ast_node_count             integer     NOT NULL,
    formula_ast_json           jsonb       NOT NULL DEFAULT '{}'::jsonb,
    boundary_witnesses_json    jsonb       NOT NULL DEFAULT '[]'::jsonb,
    witness_verified_by_human  boolean     NOT NULL DEFAULT false,
    provenance_anchor_id       text,
    formula_sha256             text        NOT NULL,
    created_by_oid             uuid,
    created_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_verified_formula_expressions_pkey PRIMARY KEY (formula_id),
    CONSTRAINT uq_supply_verified_formulas_tenant_family_code UNIQUE (tenant_id, family_code, formula_code)
);

-- evidence: src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1371
CREATE TABLE IF NOT EXISTS public.supply_operator_synthesis_handoffs (
    handoff_id                uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    family_code               text        NOT NULL,
    requested_operator_token  text        NOT NULL,
    source_equation_excerpt   text        NOT NULL DEFAULT '',
    provenance_anchor_id      text,
    handoff_status            text        NOT NULL DEFAULT 'OPEN_ADLC_PR_REQUIRED',
    pr_spec_payload_json      jsonb       NOT NULL DEFAULT '{}'::jsonb,
    handoff_sha256            text        NOT NULL,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT supply_operator_synthesis_handoffs_pkey PRIMARY KEY (handoff_id)
);

-- ---------------------------------------------------------------------------
-- Workflow flight recorder (066.sql)
-- ---------------------------------------------------------------------------
-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:219
CREATE TABLE IF NOT EXISTS public.tenant_trace_runtime_controls (
    tenant_id           uuid        NOT NULL,
    trace_detail_level  text        NOT NULL DEFAULT 'FULL_DIFFS',
    updated_by_oid      uuid,
    update_reason       text        NOT NULL DEFAULT '',
    updated_at_utc      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tenant_trace_runtime_controls_pkey PRIMARY KEY (tenant_id),
    CONSTRAINT chk_ttrc_trace_detail_level CHECK (trace_detail_level IN ('FULL_DIFFS', 'SPANS_ONLY', 'MINIMAL_ERRORS'))
);

-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:93
CREATE TABLE IF NOT EXISTS public.workflow_trace_spans (
    tenant_id             uuid        NOT NULL,
    w3c_trace_id          text        NOT NULL,
    w3c_span_id           text        NOT NULL,
    parent_span_id        text,
    service_name          text        NOT NULL,
    ring_layer            text        NOT NULL,
    port_or_stage         text        NOT NULL,
    operation_name        text        NOT NULL,
    ui_action_id          text        NOT NULL,
    actor_oid             uuid,
    status_code           text        NOT NULL,
    started_at_utc        timestamptz NOT NULL,
    duration_us           bigint      NOT NULL DEFAULT 0,
    wal_lsn_after         pg_lsn,
    input_summary_jsonb   jsonb       NOT NULL DEFAULT '{}'::jsonb,
    output_summary_jsonb  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    error_code            text,
    cartridge_epoch_sha   text,
    build_git_sha         text        NOT NULL DEFAULT 'unknown',
    CONSTRAINT workflow_trace_spans_pkey PRIMARY KEY (tenant_id, w3c_trace_id, w3c_span_id),
    CONSTRAINT chk_wts_ring_layer CHECK (ring_layer IN (
        'BROWSER_UI', 'API_GATEWAY', 'RING_3A_DRIVING_PORT', 'RING_3B_USE_CASE', 'RING_3A_DRIVEN_PORT',
        'PG16_SQL', 'KEDA_WORKER', 'AI_FOUNDRY', 'BLOB_VAULT', 'WORM_NOTARY', 'SYNC_DAEMON')),
    CONSTRAINT chk_wts_status_code CHECK (status_code IN ('OK', 'ERROR', 'ABSTAINED', 'CONFLICT_409', 'RATE_LIMITED'))
);
CREATE INDEX IF NOT EXISTS ix_wts_tenant_started
    ON public.workflow_trace_spans (tenant_id, started_at_utc DESC);

-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:366 (no writer in Python: filled by 066 capture triggers)
CREATE TABLE IF NOT EXISTS public.workflow_mutation_diffs (
    diff_seq_id           bigint      GENERATED BY DEFAULT AS IDENTITY,
    tenant_id             uuid        NOT NULL,
    w3c_trace_id          text        NOT NULL,
    w3c_span_id           text,
    tx_id                 bigint      NOT NULL DEFAULT txid_current(),
    wal_lsn               pg_lsn      NOT NULL DEFAULT pg_current_wal_lsn(),
    table_name            text        NOT NULL,
    op_kind               text        NOT NULL,
    row_pk_jsonb          jsonb       NOT NULL DEFAULT '{}'::jsonb,
    changed_fields_jsonb  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    redacted_columns      text[]      NOT NULL DEFAULT '{}',
    truncated             boolean     NOT NULL DEFAULT false,
    recorded_at_utc       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT workflow_mutation_diffs_pkey PRIMARY KEY (diff_seq_id),
    CONSTRAINT chk_wmd_op_kind CHECK (op_kind IN ('INSERT', 'UPDATE', 'DELETE'))
);
CREATE INDEX IF NOT EXISTS ix_wmd_tenant_trace
    ON public.workflow_mutation_diffs (tenant_id, w3c_trace_id, diff_seq_id);

-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:119
CREATE TABLE IF NOT EXISTS public.workflow_cognitive_witnesses (
    witness_id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                   uuid        NOT NULL,
    w3c_trace_id                text        NOT NULL,
    w3c_span_id                 text        NOT NULL,
    specialist_stage            text        NOT NULL,
    model_slot                  text        NOT NULL,
    model_deployment            text        NOT NULL,
    cartridge_epoch_sha         text,
    cognitive_prefix_sha256     text,
    rag_candidates_jsonb        jsonb       NOT NULL DEFAULT '[]'::jsonb,
    symbolic_verdict            text        NOT NULL,
    pre_pava_confidence_bps     integer,
    post_pava_confidence_bps    integer,
    physics_proof_summary_json  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    prompt_claim_blob_uri       text,
    prompt_claim_sha256         text,
    micro_inr_cost              bigint      NOT NULL DEFAULT 0,
    recorded_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT workflow_cognitive_witnesses_pkey PRIMARY KEY (witness_id)
);
CREATE INDEX IF NOT EXISTS ix_wcw_tenant_trace
    ON public.workflow_cognitive_witnesses (tenant_id, w3c_trace_id, recorded_at_utc);

-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:397 (no writer in Python: filled by 066 WORM-link triggers)
CREATE TABLE IF NOT EXISTS public.workflow_trace_worm_links (
    link_id           uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id         uuid        NOT NULL,
    w3c_trace_id      text        NOT NULL,
    w3c_span_id       text,
    worm_table_name   text        NOT NULL,
    worm_row_key      text        NOT NULL,
    row_chain_sha256  text,
    recorded_at_utc   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT workflow_trace_worm_links_pkey PRIMARY KEY (link_id)
);
CREATE INDEX IF NOT EXISTS ix_wtwl_tenant_trace
    ON public.workflow_trace_worm_links (tenant_id, w3c_trace_id, recorded_at_utc);

-- evidence: src/adapters/driven/observability/pg_workflow_trace_recorder.py:556
CREATE TABLE IF NOT EXISTS public.workflow_eval_case_captures (
    capture_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id                uuid        NOT NULL,
    source_w3c_trace_id      text        NOT NULL,
    root_cause_category      text        NOT NULL,
    target_eval_corpus       text        NOT NULL DEFAULT 'DEV_SANDBOX_REGRESSION',
    expected_behavior_jsonb  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    operator_notes           text        NOT NULL DEFAULT '',
    captured_by_oid          uuid        NOT NULL,
    cartridge_epoch_sha      text,
    review_status            text        NOT NULL DEFAULT 'STAGED_AWAITING_STEWARD_REVIEW',
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    updated_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT workflow_eval_case_captures_pkey PRIMARY KEY (capture_id),
    CONSTRAINT chk_wecc_root_cause_category CHECK (root_cause_category IN (
        'RC_01_OPTICAL_OCR_TABLE_FIDELITY', 'RC_02_RAG_RETRIEVAL_RANKING', 'RC_03_SYNONYM_LEXICON_GAP',
        'RC_04_SEMANTIC_LIFTING_PROMPT', 'RC_05_ONTOLOGY_PHYSICS_RULE', 'RC_06_CALIBRATION_ABSTENTION',
        'RC_07_CONCURRENCY_WIRING_STATE')),
    CONSTRAINT chk_wecc_target_eval_corpus CHECK (target_eval_corpus IN ('DEV_SANDBOX_REGRESSION', 'STEWARD_CANDIDATE_QUEUE'))
);


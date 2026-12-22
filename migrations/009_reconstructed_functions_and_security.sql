-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: database functions, triggers, grants, row-level security. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- =====================================================================================================
-- G_security_and_functions.sql — database-wide objects for the rebuilt quotation_engine schema.
--   Extensions, roles, sequences, SQL functions the code calls, Regime-6 partition helpers,
--   WORM guard triggers that areas B/C/D/E/F left to G, GRANT/REVOKE, row-level security.
-- Load AFTER the area A–F files. Every statement is idempotent and skips tables that do not exist,
-- so the file can be re-run at any time; `SELECT public.g_reapply_security_posture();` re-applies
-- grants + RLS after tables are added later.
-- =====================================================================================================
SET check_function_bodies = off;
SET client_min_messages = warning;

-- -----------------------------------------------------------------------------------------------------
-- 1. Extensions (vector for vector(1536)/HNSW, pg_trgm for trigram GIN, pgcrypto for gen_random_uuid)
-- -----------------------------------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- -----------------------------------------------------------------------------------------------------
-- 2. Roles (supply_sql_closure_contracts.py SupplyChiralDbRole; pg_pool.py ALLOWED_RUNTIME_DB_ROLES)
--    quotation_app (local Docker owner/superuser) does SET LOCAL ROLE into the two runtime roles.
--    quotation_admin is the Azure admin login; it is not created here.
-- -----------------------------------------------------------------------------------------------------
DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['quotation_app_runtime', 'quotation_canary_verifier', 'quotation_keda_counter_owner'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', r);
        END IF;
        -- SEC-04 posture: runtime roles never bypass RLS (probe_pg_audit_posture_ro checks this).
        BEGIN
            EXECUTE format('ALTER ROLE %I NOSUPERUSER NOBYPASSRLS', r);
        EXCEPTION WHEN insufficient_privilege THEN
            RAISE NOTICE 'G: cannot ALTER ROLE % (not superuser); left as is', r;
        END;
    END LOOP;
    -- A non-superuser owner (Azure) must be a member to SET ROLE; superusers need nothing.
    IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        BEGIN
            EXECUTE format('GRANT quotation_app_runtime, quotation_canary_verifier TO %I', current_user);
        EXCEPTION WHEN OTHERS THEN
            RAISE NOTICE 'G: could not grant runtime roles to %: %', current_user, SQLERRM;
        END;
    END IF;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 3. Free-standing sequences used with explicit nextval() in the code.
--    (supply_governance_worm_ledger_seq_id_seq, supply_transactional_outbox_outbox_seq_seq and
--     supply_epoch_promotion_seals_activation_seq_seq come from serial/identity columns in areas B/C/F.)
-- -----------------------------------------------------------------------------------------------------
-- evidence: pg_fenced_job_queue_adapter.py:263, pg_catalog_ingestion_repository.py, A triggers trg_*_progress_seq
CREATE SEQUENCE IF NOT EXISTS public.supply_job_progress_seq AS bigint START WITH 1 INCREMENT BY 1 NO CYCLE;
-- evidence: pg_catalog_compiler_repository.py:1298 (lease_token = nextval('supply_outbox_lease_token_seq'))
CREATE SEQUENCE IF NOT EXISTS public.supply_outbox_lease_token_seq AS bigint START WITH 1 INCREMENT BY 1 NO CYCLE;

-- -----------------------------------------------------------------------------------------------------
-- 4. Small helpers
-- -----------------------------------------------------------------------------------------------------

-- Tenant bound by pg_pool.tenant_scoped_tx (set_config('app.current_tenant_id', ..., true)).
-- NULL when no tenant is bound (role_scoped_read_tx, KEDA, migrations) -> tenant RLS shows nothing.
-- evidence: pg_epoch_release_repository.py:1542; contract NORMALIZE_RLS_TO_BOUND_TENANT_HELPER
CREATE OR REPLACE FUNCTION public.current_bound_tenant_uuid()
RETURNS uuid
LANGUAGE plpgsql
STABLE PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
DECLARE
    raw text := NULLIF(btrim(current_setting('app.current_tenant_id', true)), '');
BEGIN
    IF raw IS NULL THEN
        RETURN NULL;
    END IF;
    RETURN raw::uuid;
EXCEPTION WHEN invalid_text_representation THEN
    RETURN NULL;
END
$$;

-- WAL position after the caller's DML, for read-your-writes fences (canonical upper-hex text).
-- evidence: 23 call sites, e.g. pg_optical_extraction_repository.py:53 (reads row[0] as text)
CREATE OR REPLACE FUNCTION public.supply_post_dml_wal_lsn()
RETURNS text
LANGUAGE sql
VOLATILE
SET search_path = pg_catalog, public
AS $$
    SELECT CASE WHEN pg_catalog.pg_is_in_recovery()
                THEN COALESCE(pg_catalog.pg_last_wal_replay_lsn(), '0/0'::pg_lsn)::text
                ELSE pg_catalog.pg_current_wal_lsn()::text END
$$;

-- 005.sql:396-411 mirror (corpus_triage_policy.is_strictly_increasing_units without the upper bound).
CREATE OR REPLACE FUNCTION public.supply_is_strictly_increasing_smallint_array(p_units smallint[])
RETURNS boolean
LANGUAGE plpgsql
IMMUTABLE PARALLEL SAFE
SET search_path = pg_catalog, public
AS $$
DECLARE
    prev integer := 0;
    u    smallint;
BEGIN
    IF p_units IS NULL OR cardinality(p_units) = 0 THEN
        RETURN false;
    END IF;
    FOREACH u IN ARRAY p_units LOOP
        IF u IS NULL OR u < 1 OR u <= prev THEN
            RETURN false;
        END IF;
        prev := u;
    END LOOP;
    RETURN true;
END
$$;

-- Raises 42501 unless the bound tenant GUC equals p_tenant_id (used by SECURITY DEFINER functions).
CREATE OR REPLACE FUNCTION public.g_assert_bound_tenant(p_tenant_id uuid)
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF p_tenant_id IS NULL THEN
        RAISE EXCEPTION 'TENANT_ID_REQUIRED' USING ERRCODE = '22023';
    END IF;
    IF public.current_bound_tenant_uuid() IS DISTINCT FROM p_tenant_id THEN
        RAISE EXCEPTION 'TENANT_CONTEXT_MISMATCH: bound tenant % <> %',
            public.current_bound_tenant_uuid(), p_tenant_id USING ERRCODE = '42501';
    END IF;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 5. Quote turn commits (060 / 067)
-- -----------------------------------------------------------------------------------------------------

-- Atomic Beat-7 copilot turn commit + frozen S8 issuance.
-- callers: postgres_quote_case_repository.py:920 (turn) and :1141 (frozen issuance).
-- Writes demand_quote_revisions, demand_quote_worm_ledger, demand_quote_turn_events,
-- demand_frozen_quote_snapshots (frozen only), demand_transactional_outbox (when p_outbox_event_type).
CREATE OR REPLACE FUNCTION public.commit_verified_copilot_turn(
    p_tenant_id                    uuid,
    p_quote_case_uuid              uuid,
    p_revision_label               text,
    p_expected_v_live              integer[],
    p_expected_turn_seq            bigint,
    p_expected_preemption_epoch    integer,
    p_next_v_live                  integer[],
    p_next_turn_status             text,
    p_prose_gate_status            text,
    p_is_frozen_issuance           boolean,
    p_client_view_lsn              pg_lsn,
    p_mutated_spec_group_ids       text[],
    p_inline_glassbox_json         jsonb,
    p_overflow_claim_blob_uri      text,
    p_overflow_claim_sha256        text,
    p_turn_payload_sha256          text,
    p_saga_generation              integer,
    p_worm_entry_kind              text,
    p_proposer_auth_mode           text,
    p_notary_key_id                text,
    p_notary_ed25519_sig_hex       text,
    p_expected_prev_worm_sha256    text,
    p_frozen_snapshot_payload_json jsonb,
    p_outbox_event_type            text,
    p_outbox_payload_json          jsonb,
    p_idempotency_key              text,
    p_event_archive_blob_uri       text,
    p_event_archive_sha256         text,
    p_last_processed_signal_seq    bigint
)
RETURNS TABLE (committed boolean, conflict_code text, committed_turn_seq bigint, committed_wal_lsn pg_lsn)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
#variable_conflict use_column
DECLARE
    c_stages CONSTANT text[] := ARRAY[
        'S1_ENQUIRY_INGESTED', 'S2_CLASSIFIED_AND_TRIAGED', 'S3_BUYER_RFI_HOLD', 'S4_TECHNICAL_SYNTHESIS_DRAFT',
        'S5_SOURCING_LEADTIME_RESOLVED', 'S6_VALUATION_AND_TERMS_RESOLVED', 'S7_ENGINEER_WORKBENCH_REVIEW',
        'S8_FROZEN_PROPOSAL_ISSUED', 'S9_ADDENDUM_REVISION_FORK', 'S10_CLOSED_WON_PO_RECONCILED'];
    c_statuses CONSTANT text[] := ARRAY[
        'QUEUED', 'RUNNING_GUILD', 'AWAITING_ENGINEER_ASSIST', 'READY_FOR_REVIEW', 'ISSUED_FROZEN',
        'SUPERSEDED_IN_FLIGHT', 'FAILED_RECOVERABLE'];
    c_frozen_keys CONSTANT text[] := ARRAY[
        'kernel_git_sha', 'cartridge_merkle_root', 'demand_evidence_merkle_root',
        'lifted_symbolic_envelope_merkle_root', 'calibration_map_sha256',
        'compliance_and_scope_envelope_sha256', 'authority_grant_chain_sha256',
        'reproducibility_vector_sha256', 'pinned_activation_seq'];
    v_frozen      boolean := COALESCE(p_is_frozen_issuance, false);
    v_idem        text    := NULLIF(btrim(COALESCE(p_idempotency_key, '')), '');
    v_payload     jsonb   := COALESCE(p_outbox_payload_json, '{}'::jsonb);
    v_stage       text;
    rev           record;
    v_prev        text;
    v_chain       text;
    v_next_turn   bigint;
    v_epoch       integer;
    v_lsn         pg_lsn;
    v_key_scope   text;
    v_key_revoked timestamptz;
    v_outbox_idem text;
    v_trace       text;
    v_span        text;
    v_traceparent text;
    k             text;
    i             integer;
BEGIN
    PERFORM public.g_assert_bound_tenant(p_tenant_id);

    -- ---- input validation (22023 -> ValueError in the adapter) ----
    IF p_quote_case_uuid IS NULL OR NULLIF(btrim(COALESCE(p_revision_label, '')), '') IS NULL THEN
        RAISE EXCEPTION 'QUOTE_CASE_AND_REVISION_REQUIRED' USING ERRCODE = '22023';
    END IF;
    IF p_expected_v_live IS NULL OR p_next_v_live IS NULL
       OR cardinality(p_expected_v_live) <> 7 OR cardinality(p_next_v_live) <> 7
       OR array_position(p_expected_v_live, NULL) IS NOT NULL OR array_position(p_next_v_live, NULL) IS NOT NULL THEN
        RAISE EXCEPTION 'INVALID_SEVEN_SLOT_V_LIVE' USING ERRCODE = '22023';
    END IF;
    FOR i IN 1..7 LOOP
        IF p_next_v_live[i] < p_expected_v_live[i] THEN
            RAISE EXCEPTION 'V_LIVE_SLOT_REGRESSION: slot % % -> %', i, p_expected_v_live[i], p_next_v_live[i]
                USING ERRCODE = '22023';
        END IF;
    END LOOP;
    IF p_expected_turn_seq IS NULL OR p_expected_turn_seq < 0 OR p_expected_preemption_epoch IS NULL THEN
        RAISE EXCEPTION 'INVALID_EXPECTED_TURN_SEQ_OR_EPOCH' USING ERRCODE = '22023';
    END IF;
    IF p_next_turn_status IS NULL OR NOT (p_next_turn_status = ANY (c_statuses)) THEN
        RAISE EXCEPTION 'INVALID_TURN_EXEC_STATUS: %', p_next_turn_status USING ERRCODE = '22023';
    END IF;
    IF p_turn_payload_sha256 IS NULL OR p_turn_payload_sha256 !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'INVALID_TURN_PAYLOAD_SHA256' USING ERRCODE = '22023';
    END IF;
    IF p_notary_ed25519_sig_hex IS NULL OR p_notary_ed25519_sig_hex !~ '^[0-9a-f]{128}$'
       OR left(p_notary_ed25519_sig_hex, 64) = substr(p_notary_ed25519_sig_hex, 65) THEN
        RAISE EXCEPTION 'INVALID_OR_FORGED_NOTARY_SIGNATURE' USING ERRCODE = '22023';
    END IF;
    IF p_expected_prev_worm_sha256 IS NOT NULL AND lower(btrim(p_expected_prev_worm_sha256)) !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'INVALID_EXPECTED_PREV_WORM_SHA256' USING ERRCODE = '22023';
    END IF;
    IF NULLIF(btrim(COALESCE(p_worm_entry_kind, '')), '') IS NULL
       OR NULLIF(btrim(COALESCE(p_notary_key_id, '')), '') IS NULL
       OR NULLIF(btrim(COALESCE(p_proposer_auth_mode, '')), '') IS NULL THEN
        RAISE EXCEPTION 'WORM_KIND_NOTARY_KEY_AND_AUTH_MODE_REQUIRED' USING ERRCODE = '22023';
    END IF;
    IF (p_event_archive_blob_uri IS NULL) <> (p_event_archive_sha256 IS NULL) THEN
        RAISE EXCEPTION 'EVENT_ARCHIVE_URI_AND_SHA_MUST_PAIR' USING ERRCODE = '22023';
    END IF;
    IF jsonb_typeof(v_payload) <> 'object' THEN
        RAISE EXCEPTION 'OUTBOX_PAYLOAD_MUST_BE_JSON_OBJECT' USING ERRCODE = '22023';
    END IF;

    -- ---- lifecycle stage carried inside the outbox envelope (port docstring ARB-D4-R01-01) ----
    v_stage := NULLIF(btrim(COALESCE(v_payload ->> 'next_lifecycle_stage', '')), '');
    IF v_stage IS NOT NULL AND NOT (v_stage = ANY (c_stages)) THEN
        RAISE EXCEPTION 'INVALID_NEXT_LIFECYCLE_STAGE: %', v_stage USING ERRCODE = '22023';
    END IF;
    IF v_frozen THEN
        v_stage := COALESCE(v_stage, 'S8_FROZEN_PROPOSAL_ISSUED');
        IF v_stage <> 'S8_FROZEN_PROPOSAL_ISSUED' OR p_next_turn_status <> 'ISSUED_FROZEN' THEN
            RAISE EXCEPTION 'FROZEN_ISSUANCE_REQUIRES_S8_AND_ISSUED_FROZEN' USING ERRCODE = '22023';
        END IF;
        IF p_frozen_snapshot_payload_json IS NULL OR jsonb_typeof(p_frozen_snapshot_payload_json) <> 'object' THEN
            RAISE EXCEPTION 'FROZEN_SNAPSHOT_PAYLOAD_REQUIRED' USING ERRCODE = '22023';
        END IF;
        FOREACH k IN ARRAY c_frozen_keys LOOP
            IF NULLIF(btrim(COALESCE(p_frozen_snapshot_payload_json ->> k, '')), '') IS NULL THEN
                RAISE EXCEPTION 'FROZEN_SNAPSHOT_PAYLOAD_MISSING_KEY: %', k USING ERRCODE = '22023';
            END IF;
        END LOOP;
        IF v_idem IS NULL THEN
            RAISE EXCEPTION 'FROZEN_ISSUANCE_IDEMPOTENCY_KEY_REQUIRED' USING ERRCODE = '22023';
        END IF;
    END IF;

    -- ---- lock the revision head ----
    SELECT qr.lifecycle_stage, qr.turn_exec_status, qr.turn_seq, qr.preemption_epoch, qr.committed_wal_lsn,
           ARRAY[qr.v_intake, qr.v_compliance, qr.v_bom, qr.v_sourcing, qr.v_pricing, qr.v_terms, qr.v_proposal]::integer[] AS v_live
      INTO rev
      FROM public.demand_quote_revisions AS qr
     WHERE qr.tenant_id = p_tenant_id
       AND qr.quote_case_uuid = p_quote_case_uuid
       AND qr.revision_label = p_revision_label
       FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'QUOTE_REVISION_NOT_FOUND' USING ERRCODE = 'P0002';
    END IF;

    -- ---- idempotent replay (same key already committed for this revision) ----
    IF v_idem IS NOT NULL AND EXISTS (
        SELECT 1 FROM public.demand_quote_turn_events AS te
         WHERE te.tenant_id = p_tenant_id
           AND te.quote_case_uuid = p_quote_case_uuid
           AND te.revision_label = p_revision_label
           AND te.idempotency_key = v_idem) THEN
        RETURN QUERY SELECT true, 'IDEMPOTENT_REPLAY'::text, rev.turn_seq::bigint,
                            COALESCE(rev.committed_wal_lsn, pg_catalog.pg_current_wal_lsn());
        RETURN;
    END IF;

    -- ---- conflicts (committed = false; the caller maps conflict_code to OccConflictCode) ----
    IF rev.turn_exec_status = 'ISSUED_FROZEN' OR rev.lifecycle_stage = 'S8_FROZEN_PROPOSAL_ISSUED' THEN
        IF v_frozen OR p_worm_entry_kind <> 'POST_COMMIT_REVOKE_NOTICE' THEN
            RETURN QUERY SELECT false, 'REVISION_ALREADY_FROZEN'::text, rev.turn_seq::bigint, rev.committed_wal_lsn;
            RETURN;
        END IF;
    ELSIF NOT v_frozen AND v_stage = 'S8_FROZEN_PROPOSAL_ISSUED' THEN
        RAISE EXCEPTION 'NON_ISSUANCE_TURN_CANNOT_ENTER_S8_FROZEN' USING ERRCODE = '22023';
    END IF;
    IF rev.preemption_epoch IS DISTINCT FROM p_expected_preemption_epoch THEN
        RETURN QUERY SELECT false, 'PREEMPTION_EPOCH_SUPERSEDED'::text, rev.turn_seq::bigint, rev.committed_wal_lsn;
        RETURN;
    END IF;
    IF rev.v_live IS DISTINCT FROM p_expected_v_live OR rev.turn_seq IS DISTINCT FROM p_expected_turn_seq THEN
        RETURN QUERY SELECT false, 'OCC_TURN_CONFLICT'::text, rev.turn_seq::bigint, rev.committed_wal_lsn;
        RETURN;
    END IF;
    IF p_client_view_lsn IS NOT NULL AND rev.committed_wal_lsn IS NOT NULL
       AND rev.committed_wal_lsn > p_client_view_lsn THEN
        RETURN QUERY SELECT false, 'STALE_SCREEN_LSN_FENCE'::text, rev.turn_seq::bigint, rev.committed_wal_lsn;
        RETURN;
    END IF;

    -- ---- WORM chain tip (060:834-842: sha256(prev || ':' || payload_sha || ':' || sig)) ----
    SELECT lower(btrim(wl.row_chain_sha256))
      INTO v_prev
      FROM public.demand_quote_worm_ledger AS wl
     WHERE wl.tenant_id = p_tenant_id
       AND wl.quote_case_uuid = p_quote_case_uuid
       AND wl.revision_label = p_revision_label
     ORDER BY wl.ledger_seq DESC
     LIMIT 1;
    v_prev := COALESCE(v_prev, repeat('0', 64));
    IF p_expected_prev_worm_sha256 IS NOT NULL AND lower(btrim(p_expected_prev_worm_sha256)) <> v_prev THEN
        RETURN QUERY SELECT false, 'OCC_TURN_CONFLICT'::text, rev.turn_seq::bigint, rev.committed_wal_lsn;
        RETURN;
    END IF;
    v_chain := encode(sha256(convert_to(v_prev || ':' || p_turn_payload_sha256 || ':' || p_notary_ed25519_sig_hex, 'UTF8')), 'hex');

    v_next_turn := p_expected_turn_seq + 1;          -- 060:935 v_next_turn (= kleppmann fencing token)
    v_epoch := rev.preemption_epoch
               + CASE WHEN p_worm_entry_kind = 'IN_FLIGHT_PREEMPTION_COMMIT' THEN 1 ELSE 0 END;
    v_lsn := pg_catalog.pg_current_wal_lsn();

    -- ---- frozen issuance: the notary key must be registered for this tenant and not compromised ----
    IF v_frozen THEN
        SELECT nk.key_role_scope, nk.compromised_revoked_at_utc
          INTO v_key_scope, v_key_revoked
          FROM public.notary_public_keys AS nk
         WHERE nk.key_id = p_notary_key_id
           AND nk.tenant_id = p_tenant_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'NOTARY_KEY_NOT_REGISTERED_FOR_TENANT: %', p_notary_key_id USING ERRCODE = '42501';
        END IF;
        IF v_key_revoked IS NOT NULL THEN
            RAISE EXCEPTION 'NOTARY_KEY_COMPROMISED: %', p_notary_key_id USING ERRCODE = '42501';
        END IF;
    END IF;

    -- ---- 1. revision head ----
    UPDATE public.demand_quote_revisions AS qr
       SET v_intake          = p_next_v_live[1],
           v_compliance      = p_next_v_live[2],
           v_bom             = p_next_v_live[3],
           v_sourcing        = p_next_v_live[4],
           v_pricing         = p_next_v_live[5],
           v_terms           = p_next_v_live[6],
           v_proposal        = p_next_v_live[7],
           turn_seq          = v_next_turn,
           turn_exec_status  = p_next_turn_status,
           lifecycle_stage   = COALESCE(v_stage, qr.lifecycle_stage),
           preemption_epoch  = v_epoch,
           committed_wal_lsn = v_lsn,
           updated_at_utc    = now()
     WHERE qr.tenant_id = p_tenant_id
       AND qr.quote_case_uuid = p_quote_case_uuid
       AND qr.revision_label = p_revision_label;

    -- ---- 2. WORM ledger row ----
    INSERT INTO public.demand_quote_worm_ledger (
        tenant_id, quote_case_uuid, revision_label, entry_kind, turn_seq,
        prev_row_chain_sha256, turn_payload_sha256, row_chain_sha256,
        proposer_auth_mode, notary_key_id, notary_ed25519_sig_hex)
    VALUES (
        p_tenant_id, p_quote_case_uuid, p_revision_label, p_worm_entry_kind, v_next_turn,
        v_prev, p_turn_payload_sha256, v_chain,
        p_proposer_auth_mode, p_notary_key_id, p_notary_ed25519_sig_hex);

    -- ---- 3. turn event (glassbox envelope inline or claim-check overflow) ----
    INSERT INTO public.demand_quote_turn_events (
        tenant_id, quote_case_uuid, revision_label, turn_seq, turn_exec_status, prose_gate_status,
        is_frozen_issuance, mutated_spec_group_ids, inline_glassbox_json, overflow_claim_blob_uri,
        overflow_claim_sha256, sub_aggregate_digest_sha256, saga_generation, idempotency_key,
        event_archive_blob_uri, event_archive_sha256, last_processed_signal_seq)
    VALUES (
        p_tenant_id, p_quote_case_uuid, p_revision_label, v_next_turn, p_next_turn_status, p_prose_gate_status,
        v_frozen, COALESCE(p_mutated_spec_group_ids, '{}'::text[]), p_inline_glassbox_json, p_overflow_claim_blob_uri,
        lower(btrim(p_overflow_claim_sha256)), p_turn_payload_sha256, COALESCE(p_saga_generation, 1), v_idem,
        p_event_archive_blob_uri, lower(btrim(p_event_archive_sha256)), p_last_processed_signal_seq);

    -- ---- 4. frozen snapshot (S7 -> S8) ----
    IF v_frozen THEN
        INSERT INTO public.demand_frozen_quote_snapshots (
            snapshot_id, tenant_id, quote_case_uuid, revision_label, turn_seq,
            kernel_git_sha, cartridge_merkle_root, demand_evidence_merkle_root,
            lifted_symbolic_envelope_merkle_root, calibration_map_sha256, v_live_sealed,
            compliance_and_scope_envelope_sha256, authority_grant_chain_sha256, prev_worm_chain_sha256,
            kleppmann_fencing_token, reproducibility_vector_sha256, snapshot_sha256, worm_chain_sha256,
            notary_key_id, notary_key_role_scope, notary_ed25519_sig_hex, pinned_activation_seq,
            lifted_envelope_claim_blob_uri, validity_expires_at_utc, committed_wal_lsn, issued_at_utc)
        VALUES (
            gen_random_uuid(), p_tenant_id, p_quote_case_uuid, p_revision_label, v_next_turn,
            p_frozen_snapshot_payload_json ->> 'kernel_git_sha',
            lower(p_frozen_snapshot_payload_json ->> 'cartridge_merkle_root'),
            lower(p_frozen_snapshot_payload_json ->> 'demand_evidence_merkle_root'),
            lower(p_frozen_snapshot_payload_json ->> 'lifted_symbolic_envelope_merkle_root'),
            lower(p_frozen_snapshot_payload_json ->> 'calibration_map_sha256'),
            p_next_v_live,
            lower(p_frozen_snapshot_payload_json ->> 'compliance_and_scope_envelope_sha256'),
            lower(p_frozen_snapshot_payload_json ->> 'authority_grant_chain_sha256'),
            v_prev,
            v_next_turn,
            lower(p_frozen_snapshot_payload_json ->> 'reproducibility_vector_sha256'),
            lower(COALESCE(p_frozen_snapshot_payload_json ->> 'snapshot_sha256', p_turn_payload_sha256)),
            v_chain,
            p_notary_key_id, v_key_scope, p_notary_ed25519_sig_hex,
            (p_frozen_snapshot_payload_json ->> 'pinned_activation_seq')::bigint,
            p_frozen_snapshot_payload_json ->> 'lifted_envelope_claim_blob_uri',
            (p_frozen_snapshot_payload_json ->> 'validity_expires_at_utc')::timestamptz,
            v_lsn, now());
    END IF;

    -- ---- 5. transactional outbox (internal envelope keys stripped) ----
    IF p_outbox_event_type IS NOT NULL THEN
        v_outbox_idem := COALESCE(
            v_idem,
            encode(sha256(convert_to(
                'demand-outbox:' || p_tenant_id::text || ':' || p_quote_case_uuid::text || ':' || p_revision_label
                || ':' || v_next_turn::text || ':' || p_outbox_event_type, 'UTF8')), 'hex'));
        v_trace := lower(COALESCE(current_setting('app.current_trace_id', true), ''));
        v_span  := lower(COALESCE(current_setting('app.current_span_id', true), ''));
        IF v_trace ~ '^[0-9a-f]{32}$' AND v_span ~ '^[0-9a-f]{16}$' THEN
            v_traceparent := '00-' || v_trace || '-' || v_span || '-01';
        END IF;
        INSERT INTO public.demand_transactional_outbox (
            event_id, tenant_id, quote_case_uuid, revision_label, event_type, event_idempotency_key,
            payload_json, w3c_traceparent, status, lease_token, attempt_count)
        VALUES (
            gen_random_uuid(), p_tenant_id, p_quote_case_uuid, p_revision_label, p_outbox_event_type, v_outbox_idem,
            v_payload - 'cognitive_frame_pin' - 'next_lifecycle_stage', v_traceparent, 'PENDING', 0, 0);
    END IF;

    RETURN QUERY SELECT true, NULL::text, v_next_turn, v_lsn;
END
$$;

-- Single-mode verified RFQ turn persistence into demand_technical_quote_turns (upsert, OCC on v_proposal).
-- callers: rfq_turn_persistence_adapter.py:97, transactional_quote_repo.py:231 (both cast result ::text)
CREATE OR REPLACE FUNCTION public.commit_verified_quote_turn(
    p_tenant_id               uuid,
    p_quote_case_id           text,
    p_revision_label          text,
    p_lifecycle_stage         text,
    p_expected_v_proposal     bigint,
    p_v_live                  integer[],
    p_pinned_cartridge_sha256 text,
    p_snapshot_sha256         text,
    p_notary_grant_id         text,
    p_ed25519_commit_sig_hex  text,
    p_state_summary_json      jsonb,
    p_claim_check_blob_uri    text
)
RETURNS pg_lsn
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_current_v_proposal integer;
    v_lsn pg_lsn := pg_catalog.pg_current_wal_lsn();
BEGIN
    PERFORM public.g_assert_bound_tenant(p_tenant_id);
    IF NULLIF(btrim(COALESCE(p_quote_case_id, '')), '') IS NULL
       OR NULLIF(btrim(COALESCE(p_revision_label, '')), '') IS NULL
       OR NULLIF(btrim(COALESCE(p_lifecycle_stage, '')), '') IS NULL THEN
        RAISE EXCEPTION 'QUOTE_CASE_REVISION_AND_STAGE_REQUIRED' USING ERRCODE = '22023';
    END IF;
    IF p_v_live IS NULL OR cardinality(p_v_live) <> 7 OR array_position(p_v_live, NULL) IS NOT NULL THEN
        RAISE EXCEPTION 'INVALID_SEVEN_SLOT_V_LIVE' USING ERRCODE = '22023';
    END IF;
    IF p_ed25519_commit_sig_hex IS NULL OR lower(btrim(p_ed25519_commit_sig_hex)) !~ '^[0-9a-f]{128}$' THEN
        RAISE EXCEPTION 'INVALID_COMMIT_SIGNATURE_HEX' USING ERRCODE = '22023';
    END IF;

    SELECT t.v_proposal INTO v_current_v_proposal
      FROM public.demand_technical_quote_turns AS t
     WHERE t.tenant_id = p_tenant_id AND t.quote_case_id = p_quote_case_id AND t.revision_label = p_revision_label
       FOR UPDATE;
    IF FOUND THEN
        IF v_current_v_proposal IS DISTINCT FROM p_expected_v_proposal::integer THEN
            RAISE EXCEPTION 'OCC_VERSION_VECTOR_MISMATCH: v_proposal % <> expected %',
                v_current_v_proposal, p_expected_v_proposal USING ERRCODE = '40001';
        END IF;
        UPDATE public.demand_technical_quote_turns AS t
           SET lifecycle_stage = p_lifecycle_stage,
               v_intake = p_v_live[1], v_compliance = p_v_live[2], v_bom = p_v_live[3], v_sourcing = p_v_live[4],
               v_pricing = p_v_live[5], v_terms = p_v_live[6], v_proposal = p_v_live[7],
               pinned_cartridge_sha256 = p_pinned_cartridge_sha256,
               snapshot_sha256 = p_snapshot_sha256,
               notary_grant_id = p_notary_grant_id,
               ed25519_commit_sig_hex = lower(btrim(p_ed25519_commit_sig_hex)),
               committed_wal_lsn = v_lsn,
               state_summary_json = COALESCE(p_state_summary_json, '{}'::jsonb),
               claim_check_blob_uri = p_claim_check_blob_uri,
               committed_at_utc = now()
         WHERE t.tenant_id = p_tenant_id AND t.quote_case_id = p_quote_case_id AND t.revision_label = p_revision_label;
    ELSE
        INSERT INTO public.demand_technical_quote_turns (
            tenant_id, quote_case_id, revision_label, lifecycle_stage,
            v_intake, v_compliance, v_bom, v_sourcing, v_pricing, v_terms, v_proposal,
            pinned_cartridge_sha256, snapshot_sha256, notary_grant_id, ed25519_commit_sig_hex,
            committed_wal_lsn, state_summary_json, claim_check_blob_uri, committed_at_utc)
        VALUES (
            p_tenant_id, p_quote_case_id, p_revision_label, p_lifecycle_stage,
            p_v_live[1], p_v_live[2], p_v_live[3], p_v_live[4], p_v_live[5], p_v_live[6], p_v_live[7],
            p_pinned_cartridge_sha256, p_snapshot_sha256, p_notary_grant_id, lower(btrim(p_ed25519_commit_sig_hex)),
            v_lsn, COALESCE(p_state_summary_json, '{}'::jsonb), p_claim_check_blob_uri, now());
    END IF;
    RETURN v_lsn;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 6. Tenancy, auth and FinOps helpers
-- -----------------------------------------------------------------------------------------------------

-- Only writer of public.tenants. callers: pg_tenant_governance_repository.py:988 and :1966
--   (tenant_id UUID, slug str, display_name str, primary_entra_tid UUID|None)
CREATE OR REPLACE FUNCTION public.onboard_tenant_record(
    p_tenant_id         uuid,
    p_tenant_slug       text,
    p_display_name      text,
    p_primary_entra_tid uuid
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_slug text := lower(btrim(COALESCE(p_tenant_slug, '')));
BEGIN
    PERFORM public.g_assert_bound_tenant(p_tenant_id);
    IF v_slug = '' THEN
        RAISE EXCEPTION 'TENANT_SLUG_REQUIRED' USING ERRCODE = '22023';
    END IF;
    IF EXISTS (SELECT 1 FROM public.tenants t WHERE t.tenant_id = p_tenant_id) THEN
        RETURN;  -- already onboarded: idempotent
    END IF;
    IF EXISTS (SELECT 1 FROM public.tenants t WHERE t.tenant_slug = v_slug) THEN
        RAISE EXCEPTION 'TENANT_SLUG_TAKEN: %', v_slug USING ERRCODE = '23505';
    END IF;
    INSERT INTO public.tenants (tenant_id, tenant_slug, display_name, is_active, primary_entra_tid, created_at_utc)
    VALUES (p_tenant_id, v_slug, COALESCE(NULLIF(btrim(p_display_name), ''), v_slug), true, p_primary_entra_tid, now());
END
$$;

-- Global (non-tenant) rate card registration. caller: pg_tenant_governance_repository.py:1819
CREATE OR REPLACE FUNCTION public.register_calibrated_finops_rate_card(
    p_rate_card_id                        text,
    p_provider                            text,
    p_model_or_sku                        text,
    p_price_per_1k_pages_micro_usd        bigint,
    p_price_per_1m_in_uncached_micro_usd  bigint,
    p_price_per_1m_in_cached_micro_usd    bigint,
    p_price_per_1m_out_micro_usd          bigint,
    p_usd_to_inr_bps                      bigint
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF NULLIF(btrim(COALESCE(p_rate_card_id, '')), '') IS NULL THEN
        RAISE EXCEPTION 'RATE_CARD_ID_REQUIRED' USING ERRCODE = '22023';
    END IF;
    INSERT INTO public.finops_rate_cards (
        rate_card_id, provider, model_or_sku, price_per_1k_pages_micro_usd,
        price_per_1m_in_uncached_micro_usd, price_per_1m_in_cached_micro_usd,
        price_per_1m_out_micro_usd, usd_to_inr_bps)
    VALUES (
        btrim(p_rate_card_id), p_provider, p_model_or_sku, p_price_per_1k_pages_micro_usd,
        p_price_per_1m_in_uncached_micro_usd, p_price_per_1m_in_cached_micro_usd,
        p_price_per_1m_out_micro_usd, p_usd_to_inr_bps)
    ON CONFLICT (rate_card_id) DO UPDATE SET
        provider                           = EXCLUDED.provider,
        model_or_sku                       = EXCLUDED.model_or_sku,
        price_per_1k_pages_micro_usd       = EXCLUDED.price_per_1k_pages_micro_usd,
        price_per_1m_in_uncached_micro_usd = EXCLUDED.price_per_1m_in_uncached_micro_usd,
        price_per_1m_in_cached_micro_usd   = EXCLUDED.price_per_1m_in_cached_micro_usd,
        price_per_1m_out_micro_usd         = EXCLUDED.price_per_1m_out_micro_usd,
        usd_to_inr_bps                     = EXCLUDED.usd_to_inr_bps;
END
$$;

-- Cross-tenant bounded purge of expired JWT revocations. caller: pg_token_revocation_repository.py:106
--   (runs under SET LOCAL ROLE quotation_app_runtime with NO tenant GUC -> must bypass RLS).
CREATE OR REPLACE FUNCTION public.purge_expired_auth_revoked_jwt_tokens_bounded(
    p_now         timestamptz,
    p_batch_limit bigint
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_deleted bigint;
BEGIN
    IF p_now IS NULL OR p_batch_limit IS NULL OR p_batch_limit < 1 THEN
        RAISE EXCEPTION 'INVALID_PURGE_ARGUMENTS' USING ERRCODE = '22023';
    END IF;
    DELETE FROM public.auth_revoked_jwt_tokens AS a
     WHERE a.ctid IN (
               SELECT x.ctid FROM public.auth_revoked_jwt_tokens AS x
                WHERE x.expires_at_utc <= p_now
                ORDER BY x.expires_at_utc
                LIMIT LEAST(p_batch_limit, 100000)
                  FOR UPDATE SKIP LOCKED)
       AND a.expires_at_utc <= p_now;
    GET DIAGNOSTICS v_deleted = ROW_COUNT;
    RETURN v_deleted;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 7. KEDA scale-to-zero counters (cross-tenant, SECURITY DEFINER; 0 while the table does not exist)
--    infra/azure/container-apps.bicep:2425/2532/2635; postgres_demand_job_queue_adapter.py:1076
-- -----------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.count_runnable_ingestion_work_items()
RETURNS bigint
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n bigint;
BEGIN
    IF to_regclass('public.platform_fenced_jobs') IS NULL THEN RETURN 0; END IF;
    SELECT count(*) INTO n
      FROM public.platform_fenced_jobs AS j
     WHERE j.attempt_count < j.max_attempts
       AND (j.status = 'QUEUED'
            OR (j.status = 'LEASED_RUNNING' AND j.lease_expires_at IS NOT NULL AND j.lease_expires_at < now()));
    RETURN n;
END
$$;

CREATE OR REPLACE FUNCTION public.count_runnable_compiler_outbox_events()
RETURNS bigint
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n bigint;
BEGIN
    IF to_regclass('public.supply_transactional_outbox') IS NULL THEN RETURN 0; END IF;
    SELECT count(*) INTO n
      FROM public.supply_transactional_outbox AS o
     WHERE o.event_type = ANY (ARRAY['SupplySliceRegisteredV1', 'SLICE_REGISTERED', 'TEMPLATE_ASSET_STAGED',
                                     'STATUTORY_CERT_CHANGED', 'NORMATIVE_PACK_RATIFIED',
                                     'STEWARD_POLICY_OR_OVERLAY_PINNED'])
       AND o.attempt_count < 5   -- MAX_COMPILER_OUTBOX_ATTEMPTS
       AND (o.status = 'PENDING'
            OR (o.status = 'LEASED' AND o.lease_expires_at IS NOT NULL AND o.lease_expires_at < now()));
    RETURN n;
END
$$;

CREATE OR REPLACE FUNCTION public.count_runnable_demand_rfq_work_items()
RETURNS bigint
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE n bigint;
BEGIN
    IF to_regclass('public.demand_rfq_jobs') IS NULL THEN RETURN 0; END IF;
    SELECT count(*) INTO n
      FROM public.demand_rfq_jobs AS j
     WHERE j.attempt_count < j.max_attempts
       AND (j.execution_mode = 'DURABLE_KEDA_WORKER'
            OR (j.execution_mode = 'INSTANT_DRAIN' AND j.updated_at <= now() - interval '90 seconds'))
       AND (j.status IN ('QUEUED', 'FAILED_RETRYABLE')
            OR (j.status = 'RUNNING' AND (j.lease_expires_at IS NULL OR j.lease_expires_at <= now())));
    RETURN n;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 8. Security posture probe (066). caller: finops_retail_calibrator.py:615 (read-only tx as runtime role)
-- -----------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.probe_pg_audit_posture_ro()
RETURNS TABLE (
    runtime_role                text,
    rolsuper                    boolean,
    rolbypassrls                boolean,
    pgaudit_extension_installed boolean,
    pgaudit_log_setting         text,
    shared_preload_libraries    text,
    unforced_rls_table_count    bigint
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT 'quotation_app_runtime'::text,
           COALESCE((SELECT r.rolsuper FROM pg_catalog.pg_roles r WHERE r.rolname = 'quotation_app_runtime'), true),
           COALESCE((SELECT r.rolbypassrls FROM pg_catalog.pg_roles r WHERE r.rolname = 'quotation_app_runtime'), true),
           EXISTS (SELECT 1 FROM pg_catalog.pg_extension e WHERE e.extname = 'pgaudit'),
           COALESCE(current_setting('pgaudit.log', true), ''),
           COALESCE(current_setting('shared_preload_libraries', true), ''),
           (SELECT count(*) FROM pg_catalog.pg_class c
              JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
               AND c.relrowsecurity AND NOT c.relforcerowsecurity)
$$;

-- -----------------------------------------------------------------------------------------------------
-- 9. Row-level security helper (generic tenant isolation) — used by section 12 and by Regime-6 staging
-- -----------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.g_apply_tenant_rls(p_table regclass, p_policy_name text DEFAULT NULL)
RETURNS boolean
LANGUAGE plpgsql
SET search_path = pg_catalog, public
SET client_min_messages = warning
AS $$
DECLARE
    v_rel      text;
    v_type     text;
    v_nullable boolean;
    v_policy   text;
    v_expr     text;
BEGIN
    SELECT c.relname INTO v_rel FROM pg_class c WHERE c.oid = p_table;
    SELECT format_type(a.atttypid, a.atttypmod), NOT a.attnotnull
      INTO v_type, v_nullable
      FROM pg_attribute a
     WHERE a.attrelid = p_table AND a.attname = 'tenant_id' AND NOT a.attisdropped;
    IF v_type IS NULL THEN
        RETURN false;
    END IF;
    v_policy := left(COALESCE(p_policy_name, 'rls_' || v_rel || '_tenant'), 63);
    v_expr := CASE WHEN v_type = 'uuid'
                   THEN 'tenant_id = public.current_bound_tenant_uuid()'
                   ELSE 'tenant_id::text = public.current_bound_tenant_uuid()::text' END;
    IF v_nullable THEN
        v_expr := '(tenant_id IS NULL OR ' || v_expr || ')';   -- shared/global rows stay visible
    END IF;
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', p_table);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', p_table);
    EXECUTE format('DROP POLICY IF EXISTS %I ON %s', v_policy, p_table);
    EXECUTE format('CREATE POLICY %I ON %s AS PERMISSIVE FOR ALL TO PUBLIC USING (%s) WITH CHECK (%s)',
                   v_policy, p_table, v_expr, v_expr);
    RETURN true;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 10. Regime-6 per-epoch partitions (064) of the LIST(cartridge_epoch_sha) parents
--     cartridge_retrieval_chunks (area C) and cartridge_lexical_synonyms (area B).
--     Child names: <parent>_p_<first 24 hex of sha>. Staging tables are created DETACHED
--     (LIKE parent INCLUDING ALL: defaults, generated search_tsv, constraints, PK/UNIQUE/GIN/HNSW
--     indexes), get forced tenant RLS, are loaded, get a validated CHECK on the sha, then ATTACH.
-- -----------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.g_regime6_normalize_sha(p_sha text)
RETURNS text
LANGUAGE plpgsql
IMMUTABLE
SET search_path = pg_catalog, public
AS $$
DECLARE v text := lower(btrim(COALESCE(p_sha, '')));
BEGIN
    IF v !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'INVALID_CARTRIDGE_EPOCH_SHA: %', p_sha USING ERRCODE = '22023';
    END IF;
    RETURN v;
END
$$;

-- Step P3a.1: create both detached staging tables (idempotent; no-op if already attached).
CREATE OR REPLACE FUNCTION public.stage_detached_regime6_epoch_tables(p_cartridge_epoch_sha char(64))
RETURNS void
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_sha    text := public.g_regime6_normalize_sha(p_cartridge_epoch_sha);
    v_parent text;
    v_child  text;
BEGIN
    FOREACH v_parent IN ARRAY ARRAY['cartridge_retrieval_chunks', 'cartridge_lexical_synonyms'] LOOP
        IF to_regclass('public.' || v_parent) IS NULL THEN
            RAISE EXCEPTION 'REGIME6_PARENT_MISSING: public.%', v_parent USING ERRCODE = '42P01';
        END IF;
        v_child := v_parent || '_p_' || substr(v_sha, 1, 24);
        IF to_regclass('public.' || v_child) IS NULL THEN
            EXECUTE format('CREATE TABLE public.%I (LIKE public.%I INCLUDING ALL)', v_child, v_parent);
        END IF;
        PERFORM public.g_apply_tenant_rls(to_regclass('public.' || v_child));
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO quotation_app_runtime, quotation_canary_verifier', v_child);
    END LOOP;
END
$$;

-- Step P3a.4: validated CHECK on the sha so ATTACH needs no scan; refresh statistics.
CREATE OR REPLACE FUNCTION public.finalize_detached_regime6_epoch_tables(p_cartridge_epoch_sha char(64))
RETURNS void
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_sha    text := public.g_regime6_normalize_sha(p_cartridge_epoch_sha);
    v_parent text;
    v_child  text;
    v_check  text;
BEGIN
    FOREACH v_parent IN ARRAY ARRAY['cartridge_retrieval_chunks', 'cartridge_lexical_synonyms'] LOOP
        v_child := v_parent || '_p_' || substr(v_sha, 1, 24);
        IF to_regclass('public.' || v_child) IS NULL THEN
            RAISE EXCEPTION 'REGIME6_STAGING_TABLE_MISSING: public.%', v_child USING ERRCODE = '42P01';
        END IF;
        IF EXISTS (SELECT 1 FROM pg_inherits WHERE inhrelid = to_regclass('public.' || v_child)) THEN
            CONTINUE;  -- already attached
        END IF;
        v_check := v_child || '_epoch_ck';
        IF NOT EXISTS (SELECT 1 FROM pg_constraint
                        WHERE conrelid = to_regclass('public.' || v_child) AND conname = v_check) THEN
            EXECUTE format('ALTER TABLE public.%I ADD CONSTRAINT %I CHECK (cartridge_epoch_sha IS NOT NULL AND cartridge_epoch_sha = %L)',
                           v_child, v_check, v_sha);
        END IF;
        EXECUTE format('ANALYZE public.%I', v_child);
    END LOOP;
END
$$;

-- Step P3b: metadata-only ATTACH PARTITION ... FOR VALUES IN (sha). Returns the WAL LSN as text.
CREATE OR REPLACE FUNCTION public.attach_regime6_epoch_partition(p_cartridge_epoch_sha char(64))
RETURNS text
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_sha    text := public.g_regime6_normalize_sha(p_cartridge_epoch_sha);
    v_parent text;
    v_child  text;
    v_cols   text;
BEGIN
    FOREACH v_parent IN ARRAY ARRAY['cartridge_retrieval_chunks', 'cartridge_lexical_synonyms'] LOOP
        v_child := v_parent || '_p_' || substr(v_sha, 1, 24);
        IF to_regclass('public.' || v_child) IS NULL THEN
            RAISE EXCEPTION 'REGIME6_STAGING_TABLE_MISSING: public.%', v_child USING ERRCODE = '42P01';
        END IF;
        IF EXISTS (SELECT 1 FROM pg_inherits WHERE inhrelid = to_regclass('public.' || v_child)) THEN
            CONTINUE;
        END IF;
        IF (SELECT relkind FROM pg_class WHERE oid = to_regclass('public.' || v_parent)) = 'p' THEN
            EXECUTE format('ALTER TABLE public.%I ATTACH PARTITION public.%I FOR VALUES IN (%L)', v_parent, v_child, v_sha);
        ELSE
            -- Parent is not partitioned: fold the staged rows into it and drop the staging table.
            SELECT string_agg(quote_ident(a.attname), ', ' ORDER BY a.attnum) INTO v_cols
              FROM pg_attribute a
             WHERE a.attrelid = to_regclass('public.' || v_parent) AND a.attnum > 0
               AND NOT a.attisdropped AND a.attgenerated = '';
            EXECUTE format('INSERT INTO public.%I (%s) SELECT %s FROM public.%I ON CONFLICT DO NOTHING',
                           v_parent, v_cols, v_cols, v_child);
            EXECUTE format('DROP TABLE public.%I', v_child);
        END IF;
    END LOOP;
    RETURN public.supply_post_dml_wal_lsn();
END
$$;

-- Pooled seal path (pg_epoch_release_repository.py:1118): stage both detached tables, return bare names.
CREATE OR REPLACE FUNCTION public.prepare_sealed_regime6_staging_for_tenant(
    p_tenant_id           uuid,
    p_cartridge_epoch_sha char(64)
)
RETURNS TABLE (chunks_partition_name text, synonyms_partition_name text)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_sha text := public.g_regime6_normalize_sha(p_cartridge_epoch_sha);
BEGIN
    PERFORM public.g_assert_bound_tenant(p_tenant_id);
    PERFORM public.stage_detached_regime6_epoch_tables(v_sha);
    RETURN QUERY SELECT 'cartridge_retrieval_chunks_p_' || substr(v_sha, 1, 24),
                        'cartridge_lexical_synonyms_p_' || substr(v_sha, 1, 24);
END
$$;

-- Pooled seal path (pg_epoch_release_repository.py:1311): CHECK + ATTACH both, return WAL LSN text.
CREATE OR REPLACE FUNCTION public.finalize_and_attach_sealed_regime6_for_tenant(
    p_tenant_id           uuid,
    p_cartridge_epoch_sha char(64)
)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_sha text := public.g_regime6_normalize_sha(p_cartridge_epoch_sha);
BEGIN
    PERFORM public.g_assert_bound_tenant(p_tenant_id);
    PERFORM public.finalize_detached_regime6_epoch_tables(v_sha);
    RETURN public.attach_regime6_epoch_partition(v_sha);
END
$$;

-- 056 retired helper: fails closed (contract RETIRED_056_FAIL_CLOSED_DENIED). Not called by the code.
CREATE OR REPLACE FUNCTION public.ensure_regime6_epoch_partition_for_sealed_epoch(p_cartridge_epoch_sha char(64))
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
    RAISE EXCEPTION 'REGIME6_HELPER_RETIRED_056: use prepare_sealed_regime6_staging_for_tenant'
        USING ERRCODE = '42501';
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 11. WORM guard trigger functions left to G by area C (names from SUPPLY_UNPINNED_SEARCH_PATH_FUNCTIONS).
--     F owns trg_forbid_worm_mutation(); B owns its three trg_guard_*; not redefined here.
-- -----------------------------------------------------------------------------------------------------

-- supply_cartridge_epochs: only active_flag / revocation_mode may change (code UPDATEs at
-- pg_epoch_release_repository.py:1067, pg_tenant_governance_repository.py:1488/1556/1569,
-- pg_supply_governance_and_brake_repository.py:625). DELETE is forbidden.
CREATE OR REPLACE FUNCTION public.trg_guard_supply_cartridge_epochs_immutability()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (to_jsonb(NEW) - 'active_flag' - 'revocation_mode') IS DISTINCT FROM
           (to_jsonb(OLD) - 'active_flag' - 'revocation_mode') THEN
            RAISE EXCEPTION 'SUPPLY_CARTRIDGE_EPOCH_IMMUTABLE: only active_flag/revocation_mode may change (epoch %)', OLD.epoch_id
                USING ERRCODE = 'insufficient_privilege';
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'SUPPLY_CARTRIDGE_EPOCH_WORM: % on supply_cartridge_epochs is forbidden', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END
$$;

-- supply_template_pack_bindings: rows sealed into an epoch (cartridge_epoch_sha NOT NULL) are frozen;
-- draft rows (cartridge_epoch_sha IS NULL) stay writable (pg_proposal_template_repository.py:558 etc.).
CREATE OR REPLACE FUNCTION public.trg_forbid_sealed_template_pack_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    IF OLD.cartridge_epoch_sha IS NOT NULL THEN
        RAISE EXCEPTION 'SEALED_TEMPLATE_PACK_IMMUTABLE: % on sealed binding % is forbidden', TG_OP, OLD.pack_binding_id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;

DO $$
DECLARE
    t text;
BEGIN
    IF to_regclass('public.supply_cartridge_epochs') IS NOT NULL THEN
        DROP TRIGGER IF EXISTS trg_supply_cartridge_epochs_immutability ON public.supply_cartridge_epochs;
        CREATE TRIGGER trg_supply_cartridge_epochs_immutability
            BEFORE UPDATE OR DELETE ON public.supply_cartridge_epochs
            FOR EACH ROW EXECUTE FUNCTION public.trg_guard_supply_cartridge_epochs_immutability();
    END IF;
    IF to_regclass('public.supply_template_pack_bindings') IS NOT NULL THEN
        DROP TRIGGER IF EXISTS trg_supply_template_pack_bindings_sealed ON public.supply_template_pack_bindings;
        CREATE TRIGGER trg_supply_template_pack_bindings_sealed
            BEFORE UPDATE OR DELETE ON public.supply_template_pack_bindings
            FOR EACH ROW EXECUTE FUNCTION public.trg_forbid_sealed_template_pack_mutation();
    END IF;
    -- BEFORE TRUNCATE guards (contract ADD_BEFORE_TRUNCATE_AND_REVOKE) on the pre-054 WORM tables that
    -- have none yet, using F's shared trg_forbid_worm_mutation().
    IF to_regprocedure('public.trg_forbid_worm_mutation()') IS NOT NULL THEN
        FOREACH t IN ARRAY ARRAY[
            'notary_public_keys', 'supply_consumer_inbox', 'finops_rate_cards', 'finops_usage_ledger',
            'supply_governance_worm_ledger', 'supply_steward_triage_pins', 'supply_batch_manifest_pins',
            'supply_cartridge_epochs', 'supply_output_template_assets', 'supply_template_pack_bindings',
            'supply_precedent_mining_runs', 'supply_canary_promotion_receipts', 'supply_anchor_shift_rebase_receipts',
            'supply_family_safety_envelope_approvals', 'supply_epoch_promotion_seals', 'supply_coordinate_anchors'] LOOP
            CONTINUE WHEN to_regclass('public.' || t) IS NULL;
            CONTINUE WHEN EXISTS (
                SELECT 1 FROM pg_trigger tg
                 WHERE tg.tgrelid = to_regclass('public.' || t) AND NOT tg.tgisinternal
                   AND (tg.tgtype & 32) <> 0);          -- TRIGGER_TYPE_TRUNCATE already present
            EXECUTE format('CREATE TRIGGER %I BEFORE TRUNCATE ON public.%I FOR EACH STATEMENT EXECUTE FUNCTION public.trg_forbid_worm_mutation()',
                           left('trg_' || t || '_forbid_truncate', 63), t);
        END LOOP;
    END IF;
END
$$;

-- -----------------------------------------------------------------------------------------------------
-- 12. GRANTs, REVOKEs and RLS — one re-runnable procedure-like function, applied at the end of this file.
-- -----------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.g_reapply_security_posture()
RETURNS text
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    -- Tables whose rows must stay visible without a tenant GUC (role_scoped_read_tx readers).
    c_no_rls CONSTANT text[] := ARRAY['tenants', 'schema_migrations'];
    -- Policy names recorded in SUPPLY_INLINE_RLS_POLICIES_TO_NORMALIZE.
    c_named CONSTANT text[][] := ARRAY[
        ['supply_finops_invoice_calibrations', 'rls_finops_invoice_calibrations_tenant'],
        ['supply_tenant_band_b_policies', 'rls_supply_band_b_policies_tenant'],
        ['supply_skill_playbooks', 'rls_supply_skill_playbooks_tenant'],
        ['supply_skill_reference_slices', 'rls_supply_skill_reference_slices_tenant'],
        ['supply_verified_formula_expressions', 'rls_supply_verified_formulas_tenant'],
        ['supply_operator_synthesis_handoffs', 'rls_supply_operator_handoffs_tenant'],
        ['auth_revoked_jwt_tokens', 'rls_auth_revoked_jwt_tokens'],
        ['supply_epoch_safety_cosigns', 'rls_supply_epoch_safety_cosigns'],
        ['supply_pending_lane2_epoch_proposals', 'rls_supply_pending_lane2_proposals'],
        ['demand_technical_quote_turns', 'rls_demand_technical_quote_turns']];
    -- Append-only tables: DELETE revoked from the runtime roles; UPDATE revoked where no code updates them.
    c_worm_no_update CONSTANT text[] := ARRAY[
        'supply_consumer_inbox', 'finops_usage_ledger', 'supply_governance_worm_ledger',
        'supply_steward_triage_pins', 'supply_batch_manifest_pins', 'supply_output_template_assets',
        'supply_precedent_mining_runs', 'supply_canary_promotion_receipts', 'supply_anchor_shift_rebase_receipts',
        'supply_epoch_promotion_seals', 'demand_quote_worm_ledger', 'demand_frozen_quote_snapshots',
        'demand_read_audit_events'];
    c_worm_no_delete CONSTANT text[] := ARRAY[
        'notary_public_keys', 'supply_consumer_inbox', 'finops_rate_cards', 'finops_usage_ledger',
        'supply_governance_worm_ledger', 'supply_steward_triage_pins', 'supply_batch_manifest_pins',
        'supply_cartridge_epochs', 'supply_output_template_assets', 'supply_template_pack_bindings',
        'supply_precedent_mining_runs', 'supply_canary_promotion_receipts', 'supply_anchor_shift_rebase_receipts',
        'supply_family_safety_envelope_approvals', 'supply_epoch_promotion_seals', 'supply_coordinate_anchors',
        'demand_quote_worm_ledger', 'demand_frozen_quote_snapshots', 'demand_read_audit_events'];
    c_views_lockdown CONSTANT text[] := ARRAY[
        'v_supply_physics_steward_overlays', 'v_supply_corrosion_steward_overlays',
        'v_active_physics_divisor_and_bound_overlays'];
    c_definer_fns CONSTANT text[] := ARRAY[
        'public.commit_verified_copilot_turn(uuid,uuid,text,integer[],bigint,integer,integer[],text,text,boolean,pg_lsn,text[],jsonb,text,text,text,integer,text,text,text,text,text,jsonb,text,jsonb,text,text,text,bigint)',
        'public.commit_verified_quote_turn(uuid,text,text,text,bigint,integer[],text,text,text,text,jsonb,text)',
        'public.onboard_tenant_record(uuid,text,text,uuid)',
        'public.register_calibrated_finops_rate_card(text,text,text,bigint,bigint,bigint,bigint,bigint)',
        'public.purge_expired_auth_revoked_jwt_tokens_bounded(timestamptz,bigint)',
        'public.count_runnable_ingestion_work_items()',
        'public.count_runnable_compiler_outbox_events()',
        'public.count_runnable_demand_rfq_work_items()',
        'public.probe_pg_audit_posture_ro()',
        'public.prepare_sealed_regime6_staging_for_tenant(uuid,character)',
        'public.finalize_and_attach_sealed_regime6_for_tenant(uuid,character)',
        'public.ensure_regime6_epoch_partition_for_sealed_epoch(character)'];
    rec       record;
    v_name    text;
    v_policy  text;
    i         integer;
    n_rls     integer := 0;
    n_grant   integer := 0;
BEGIN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO quotation_app_runtime, quotation_canary_verifier, quotation_keda_counter_owner';

    -- Tables, partitioned tables, views, matviews (extension-owned objects excluded).
    FOR rec IN
        SELECT c.oid, c.relname, c.relkind
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                             AND d.objid = c.oid AND d.deptype = 'e')
    LOOP
        IF rec.relkind = 'm' THEN
            EXECUTE format('GRANT SELECT ON public.%I TO quotation_app_runtime, quotation_canary_verifier', rec.relname);
        ELSE
            -- The canary verifier gets the same DML as the runtime role: the canary workers' pools
            -- (bootstrap/canary_jobs.py) default to it and write compiler/epoch/safety tables.
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO quotation_app_runtime, quotation_canary_verifier', rec.relname);
            EXECUTE format('REVOKE TRUNCATE, REFERENCES, TRIGGER ON public.%I FROM quotation_app_runtime, quotation_canary_verifier, PUBLIC', rec.relname);
        END IF;
        n_grant := n_grant + 1;
        IF rec.relkind = 'v' THEN
            -- Views run with the caller's rights so base-table RLS applies (owner is superuser locally).
            EXECUTE format('ALTER VIEW public.%I SET (security_invoker = true)', rec.relname);
        END IF;
    END LOOP;

    FOREACH v_name IN ARRAY c_worm_no_update LOOP
        IF to_regclass('public.' || v_name) IS NOT NULL THEN
            EXECUTE format('REVOKE UPDATE ON public.%I FROM quotation_app_runtime, quotation_canary_verifier', v_name);
        END IF;
    END LOOP;
    FOREACH v_name IN ARRAY c_worm_no_delete LOOP
        IF to_regclass('public.' || v_name) IS NOT NULL THEN
            EXECUTE format('REVOKE DELETE ON public.%I FROM quotation_app_runtime, quotation_canary_verifier', v_name);
        END IF;
    END LOOP;
    FOREACH v_name IN ARRAY c_views_lockdown LOOP
        IF to_regclass('public.' || v_name) IS NOT NULL THEN
            EXECUTE format('REVOKE INSERT, UPDATE, DELETE ON public.%I FROM quotation_app_runtime, quotation_canary_verifier, PUBLIC', v_name);
        END IF;
    END LOOP;

    -- KEDA counter owner: read access to the three counted queues.
    FOREACH v_name IN ARRAY ARRAY['platform_fenced_jobs', 'supply_transactional_outbox', 'demand_rfq_jobs'] LOOP
        IF to_regclass('public.' || v_name) IS NOT NULL THEN
            EXECUTE format('GRANT SELECT ON public.%I TO quotation_keda_counter_owner', v_name);
        END IF;
    END LOOP;

    -- Sequences: runtime roles may nextval(); PUBLIC gets nothing (contract REVOKE_PUBLIC_SEQUENCE_PRIVILEGES).
    FOR rec IN
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind = 'S'
    LOOP
        EXECUTE format('REVOKE ALL ON SEQUENCE public.%I FROM PUBLIC', rec.relname);
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE public.%I TO quotation_app_runtime, quotation_canary_verifier', rec.relname);
    END LOOP;

    -- Functions: everything non-extension is executable by the runtime roles; SECURITY DEFINER ones
    -- are not executable by PUBLIC.
    FOR rec IN
        SELECT p.oid::regprocedure AS sig, p.prosecdef
          FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
         WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p')
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass
                             AND d.objid = p.oid AND d.deptype = 'e')
    LOOP
        IF rec.prosecdef THEN
            EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', rec.sig);
        END IF;
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO quotation_app_runtime, quotation_canary_verifier', rec.sig);
    END LOOP;
    FOREACH v_name IN ARRAY c_definer_fns LOOP
        IF to_regprocedure(v_name) IS NOT NULL THEN
            EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', v_name);
            EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO quotation_app_runtime, quotation_canary_verifier', v_name);
        END IF;
    END LOOP;
    FOREACH v_name IN ARRAY ARRAY['public.count_runnable_ingestion_work_items()',
                                  'public.count_runnable_compiler_outbox_events()',
                                  'public.count_runnable_demand_rfq_work_items()'] LOOP
        EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO quotation_keda_counter_owner', v_name);
    END LOOP;

    -- Row-level security: every public table/partition with a tenant_id column, except c_no_rls.
    FOR rec IN
        SELECT c.oid, c.relname
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
           AND NOT (c.relname = ANY (c_no_rls))
           AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
                         AND a.attname = 'tenant_id' AND NOT a.attisdropped)
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                             AND d.objid = c.oid AND d.deptype = 'e')
    LOOP
        v_policy := NULL;
        FOR i IN 1..array_length(c_named, 1) LOOP
            IF c_named[i][1] = rec.relname THEN
                v_policy := c_named[i][2];
            END IF;
        END LOOP;
        -- Drop a generic policy left by an earlier run under a different name.
        IF v_policy IS NOT NULL THEN
            EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', left('rls_' || rec.relname || '_tenant', 63), rec.relname);
        END IF;
        IF public.g_apply_tenant_rls(rec.oid::regclass, v_policy) THEN
            n_rls := n_rls + 1;
        END IF;
    END LOOP;

    -- Extra narrowing GUCs set by the code before specific reads (RESTRICTIVE, SELECT only).
    IF to_regclass('public.demand_installed_base_assets') IS NOT NULL THEN
        EXECUTE 'DROP POLICY IF EXISTS rls_demand_installed_base_assets_buyer ON public.demand_installed_base_assets';
        EXECUTE $p$CREATE POLICY rls_demand_installed_base_assets_buyer ON public.demand_installed_base_assets
                   AS RESTRICTIVE FOR SELECT TO PUBLIC
                   USING (buyer_account_id::text = NULLIF(current_setting('app.current_buyer_account_id', true), ''))$p$;
    END IF;
    IF to_regclass('public.partner_scoped_lexical_aliases') IS NOT NULL THEN
        EXECUTE 'DROP POLICY IF EXISTS rls_partner_scoped_lexical_aliases_partner ON public.partner_scoped_lexical_aliases';
        EXECUTE $p$CREATE POLICY rls_partner_scoped_lexical_aliases_partner ON public.partner_scoped_lexical_aliases
                   AS RESTRICTIVE FOR SELECT TO PUBLIC
                   USING (partner_profile_id::text = NULLIF(current_setting('app.current_partner_profile_id', true), ''))$p$;
    END IF;

    -- Any other table that has RLS enabled (e.g. by an area) is forced too (posture: 0 unforced).
    FOR rec IN
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND c.relrowsecurity AND NOT c.relforcerowsecurity
    LOOP
        EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', rec.relname);
    END LOOP;

    RETURN format('granted %s relations; tenant RLS on %s tables', n_grant, n_rls);
END
$$;

-- Objects created later by this owner get the runtime grants automatically.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO quotation_app_runtime, quotation_canary_verifier;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO quotation_app_runtime, quotation_canary_verifier;

SELECT public.g_reapply_security_posture();

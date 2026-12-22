-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: extensions, roles, sequences. Assumptions and open questions are listed in docs/schema-reconstruction.md.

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

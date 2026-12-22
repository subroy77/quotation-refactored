-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: foreign keys and views that span areas. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- ---- from area: catalog ingestion ----
-- None: no code path deletes from these tables, relies on cascades, or handles
-- ForeignKeyViolation (grep: no DELETE/TRUNCATE, no psycopg error handling in area A).

-- ---- from area: catalog compiler and safety ----
-- No foreign keys: no code path relies on cascades or FK-violation handling for these tables.
-- The view below depends on area C's supply_steward_curation_overlays, so it is created here (this section
-- runs after every area's tables) and only when that table exists.
-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:632 (reader), :727 (overlay writer, target_field_path = 'hydrotest_divisor:' || scope_tuple_key)
DO $$
BEGIN
    IF to_regclass('public.supply_steward_curation_overlays') IS NOT NULL THEN
        EXECUTE $v$
            CREATE OR REPLACE VIEW public.v_supply_physics_steward_overlays
            WITH (security_invoker = true, security_barrier = true) AS
            SELECT o.overlay_id,
                   o.tenant_id,
                   o.family_code AS target_family_code,
                   o.variant_partition_key,
                   regexp_replace(o.target_field_path, '^hydrotest_divisor:', '') AS scope_tuple_key,
                   o.premise_bbox_sha256,
                   o.test_to_mawp_divisor,
                   o.override_p_max_bar_g,
                   o.override_t_max_c,
                   o.steward_oid AS ratified_by_steward_oid,
                   o.steward_pin_id,
                   o.rationale,
                   o.lifecycle_state,
                   o.rebase_state,
                   o.created_at_utc,
                   o.updated_at_utc
              FROM public.supply_steward_curation_overlays o
             WHERE o.overlay_domain = 'PHYSICS_DIVISOR_AND_BOUND_PIN'
        $v$;
    END IF;
END
$$;

-- ---- from area: catalog epochs, studio, guild ----
-- None: no code path depends on cascade/FK-violation behaviour for these tables (see notes).

-- ---- from area: quotation core ----
-- None: no code path depends on cascade deletes or handles FK violations for these tables.

-- ---- from area: quotation governance and FinOps ----
-- None added: no code path in this area relies on cascades or handles FK violations
-- (see notes for candidate FKs).

-- View: live DEMAND-pool slot bindings for the control room (selects only from this area's table).
-- evidence: src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:1198
CREATE OR REPLACE VIEW public.v_demand_live_model_slot_bindings
WITH (security_invoker = true) AS
SELECT binding_id,
       tenant_id,
       plane_quota_pool,
       logical_slot_code,
       provider_vendor,
       azure_region,
       azure_geography,
       deployment_sku,
       deployment_name,
       model_family_lineage,
       pinned_model_version,
       embedding_dimensions,
       zdr_abuse_opt_out_enabled,
       tpm_quota_limit,
       rate_card_id,
       is_active,
       created_at_utc
  FROM public.supply_model_slot_bindings
 WHERE is_active = TRUE
   AND plane_quota_pool = 'DEMAND_LIVE_75PCT_POOL';

-- ---- from area: platform, security, tenancy ----
-- None: no code path in this area relies on cascades or catches FK violations. In particular there is
-- deliberately no tenant_id -> tenants FK: sign-in falls back to a uuid5/explicit tenant id when no
-- tenants row maps the Entra tid, and users/user_role_grants are still upserted for that id.

-- Reconstructed 2026-12-19 from the SQL in the application code; NOT the original migration.
-- The original migrations 001-071 were missing from this copy of the project. This file was
-- rebuilt by reading every query, then checked by compiling all of the code's static SQL against it.
-- Source area: catalog compiler and safety. Assumptions and open questions are listed in docs/schema-reconstruction.md.

-- Area B: catalog compiler, safety compiler, precedent miner / canary, transactional outbox + consumer inbox.
-- Reconstructed from the SQL the code runs (see B_catalog_compiler_safety.notes.md).

-- ===========================================================================
-- Outbox / inbox
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1298 (lease scan), catalog_ingestion/pg_cohort_barrier_repository.py:1185 (insert RETURNING outbox_seq)
-- outbox_seq is bigserial: closure contract names its sequence supply_transactional_outbox_outbox_seq_seq.
CREATE TABLE IF NOT EXISTS public.supply_transactional_outbox (
    outbox_seq             bigserial PRIMARY KEY,
    event_id               uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    event_type             text        NOT NULL,
    event_idempotency_key  text        NOT NULL,
    target_family_code     text        NOT NULL,
    family_epoch           bigint      NOT NULL DEFAULT 1,
    slice_id               uuid,
    status                 text        NOT NULL DEFAULT 'PENDING',
    payload_json           jsonb       NOT NULL DEFAULT '{}'::jsonb,
    attempt_count          integer     NOT NULL DEFAULT 0,
    lease_owner            text,
    lease_token            bigint,
    lease_expires_at       timestamptz,
    processed_at           timestamptz,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_transactional_outbox_tenant_idem UNIQUE (tenant_id, event_idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_supply_transactional_outbox_runnable
    ON public.supply_transactional_outbox (tenant_id, event_type, created_at_utc, outbox_seq)
    WHERE status IN ('PENDING', 'LEASED');
CREATE INDEX IF NOT EXISTS idx_supply_transactional_outbox_tenant_seq
    ON public.supply_transactional_outbox (tenant_id, outbox_seq);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1393, queue/pg_fenced_job_queue_adapter.py:647, state_store/postgres_demand_job_queue_adapter.py:855
-- outbox_seq is not an FK: the demand job queue records its own sequence numbers here.
CREATE TABLE IF NOT EXISTS public.supply_consumer_inbox (
    consumer_group         text        NOT NULL,
    event_idempotency_key  text        NOT NULL,
    tenant_id              uuid        NOT NULL,
    outbox_seq             bigint      NOT NULL,
    outcome_status         text        NOT NULL DEFAULT 'APPLIED_DELTA',
    processed_at_utc       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_consumer_inbox PRIMARY KEY (consumer_group, event_idempotency_key)
);

-- ===========================================================================
-- Rolling compilation build + compiled artifacts
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:336 (ON CONFLICT (tenant_id) WHERE build_state = 'DRAFT_ROLLING')
CREATE TABLE IF NOT EXISTS public.supply_compilation_builds (
    build_id                  uuid        PRIMARY KEY,
    tenant_id                 uuid        NOT NULL,
    parent_epoch_id           uuid,
    build_state               text        NOT NULL DEFAULT 'DRAFT_ROLLING',
    extractor_consumer_group  text        NOT NULL,
    compiled_family_count     integer     NOT NULL DEFAULT 0,
    gate_g2_verified_count    integer     NOT NULL DEFAULT 0,
    oem_tuple_row_count       integer     NOT NULL DEFAULT 0,
    open_red_conflict_count   integer     NOT NULL DEFAULT 0,
    progress_seq              bigint      NOT NULL DEFAULT 0,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    updated_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_compilation_builds_tenant_build UNIQUE (tenant_id, build_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_supply_compilation_builds_one_rolling
    ON public.supply_compilation_builds (tenant_id)
    WHERE build_state = 'DRAFT_ROLLING';

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:2143
CREATE TABLE IF NOT EXISTS public.supply_build_family_slots (
    tenant_id              uuid        NOT NULL,
    build_id               uuid        NOT NULL,
    family_code            text        NOT NULL,
    variant_partition_key  text        NOT NULL,
    ast_origin_build_id    uuid,
    disposition            text        NOT NULL DEFAULT 'PROMOTE_CANDIDATE_DELTA',
    slot_hash_sha256       text,
    morphology_archetype   text,
    authority_tier         text,
    gate_g2_passed         boolean     NOT NULL DEFAULT false,
    gate_g2_sample_count   integer     NOT NULL DEFAULT 0,
    open_conflict_count    integer     NOT NULL DEFAULT 0,
    oem_row_count          integer     NOT NULL DEFAULT 0,
    source_slice_ids       uuid[]      NOT NULL DEFAULT '{}'::uuid[],
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    updated_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_build_family_slots PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1863
CREATE TABLE IF NOT EXISTS public.supply_compiled_family_grammars (
    tenant_id                    uuid        NOT NULL,
    build_id                     uuid        NOT NULL,
    family_code                  text        NOT NULL,
    variant_partition_key        text        NOT NULL,
    display_title                text        NOT NULL,
    authority_tier               text        NOT NULL,
    morphology_archetype         text        NOT NULL,
    printed_prefix_token         text,
    slot_delimiter               text,
    use_common_host_slots        boolean     NOT NULL DEFAULT false,
    fallback_text_synth_enabled  boolean     NOT NULL DEFAULT false,
    grammar_ast_json             jsonb       NOT NULL,
    reduced_domain_summary_json  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    gate_g2_passed               boolean     NOT NULL DEFAULT false,
    gate_g2_total_samples        integer     NOT NULL DEFAULT 0,
    gate_g2_passed_samples       integer     NOT NULL DEFAULT 0,
    gate_g2_proof_samples_json   jsonb       NOT NULL DEFAULT '[]'::jsonb,
    primary_artifact_id          uuid,
    primary_filename             text        NOT NULL DEFAULT '',
    primary_page_number          integer     NOT NULL DEFAULT 1,
    primary_anchor_id            uuid,
    primary_bbox_bps_json        jsonb,
    ast_sha256                   text        NOT NULL,
    compiled_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_compiled_family_grammars PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1963 (RETURNING oem_row_id; oem_row_id is a uuid5)
CREATE TABLE IF NOT EXISTS public.supply_compiled_oem_matrices (
    oem_row_id              uuid        PRIMARY KEY,
    tenant_id               uuid        NOT NULL,
    build_id                uuid        NOT NULL,
    family_code             text        NOT NULL,
    variant_partition_key   text        NOT NULL,
    oem_brand_name          text,
    oem_model_code          text        NOT NULL,
    instrument_principle    text,
    pressure_basis_kind     text,
    p_min_bar_g             numeric,
    p_max_bar_g             numeric,
    t_min_c                 numeric,
    t_max_c                 numeric,
    sg_min                  numeric,
    sg_max                  numeric,
    ingress_protection      text,
    ex_temperature_class    text,
    tuple_attributes_json   jsonb       NOT NULL DEFAULT '{}'::jsonb,
    source_artifact_id      uuid,
    source_filename         text,
    source_page_number      integer,
    source_anchor_id        uuid,
    bbox_bps_json           jsonb,
    is_active_row           boolean     NOT NULL DEFAULT true,
    row_sha256              text,
    country_of_origin_iso2  text,
    origin_classification   text,
    compiled_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_compiled_oem_matrices_model
        UNIQUE (tenant_id, build_id, family_code, variant_partition_key, oem_model_code)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:2040
CREATE TABLE IF NOT EXISTS public.supply_compiled_oem_barrier_couplings (
    coupling_id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    build_id                uuid        NOT NULL,
    oem_row_id              uuid        NOT NULL,
    family_code             text        NOT NULL,
    variant_partition_key   text        NOT NULL,
    oem_model_code          text,
    coupling_disposition    text        NOT NULL,
    companion_device_code   text        NOT NULL,
    companion_display_name  text,
    safety_rationale        text,
    trigger_condition_expr  text,
    source_anchor_id        uuid,
    bbox_bps_json           jsonb,
    is_active_row           boolean     NOT NULL DEFAULT true,
    compiled_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_compiled_oem_barrier_couplings
        UNIQUE (tenant_id, build_id, oem_row_id, companion_device_code)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:2095
CREATE TABLE IF NOT EXISTS public.supply_reconciliation_conflict_tickets (
    ticket_id                      uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                      uuid        NOT NULL,
    build_id                       uuid        NOT NULL,
    family_code                    text        NOT NULL,
    variant_partition_key          text        NOT NULL,
    authority_domain               text        NOT NULL,
    field_key                      text        NOT NULL,
    conflict_code                  text        NOT NULL,
    severity                       text        NOT NULL,
    status                         text        NOT NULL DEFAULT 'OPEN',
    conservative_floor_value_json  jsonb,
    competing_claims_json          jsonb       NOT NULL DEFAULT '[]'::jsonb,
    resolved_by_oid                uuid,
    resolved_pin_id                uuid,
    resolution_note                text,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_reconciliation_conflict_tickets
        UNIQUE (tenant_id, build_id, family_code, variant_partition_key, authority_domain, field_key, conflict_code)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1149
CREATE TABLE IF NOT EXISTS public.supply_extracted_slice_irs (
    slice_ir_id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    slice_id               uuid        NOT NULL,
    artifact_id            uuid        NOT NULL,
    extraction_gen         integer     NOT NULL,
    consumer_group         text        NOT NULL,
    target_family_code     text        NOT NULL,
    variant_partition_key  text        NOT NULL,
    c_tier                 text        NOT NULL,
    slice_role             text        NOT NULL,
    market_scope           text        NOT NULL,
    active_domains_mask    text[]      NOT NULL DEFAULT '{}'::text[],
    extracted_bundle_json  jsonb       NOT NULL,
    bundle_sha256          text        NOT NULL,
    primary_page_number    integer     NOT NULL DEFAULT 1,
    primary_anchor_id      uuid,
    primary_bbox_bps_json  jsonb,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_extracted_slice_irs UNIQUE (tenant_id, slice_id, extraction_gen, consumer_group)
);
CREATE INDEX IF NOT EXISTS idx_supply_extracted_slice_irs_family
    ON public.supply_extracted_slice_irs (tenant_id, target_family_code, variant_partition_key);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1191, pg_rule_graph_adapter.py:171
CREATE TABLE IF NOT EXISTS public.supply_family_dependency_edges (
    edge_id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         uuid        NOT NULL,
    build_id          uuid        NOT NULL,
    from_family_code  text        NOT NULL,
    to_family_code    text        NOT NULL,
    dependency_kind   text        NOT NULL,
    rationale         text,
    created_at_utc    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_family_dependency_edges
        UNIQUE (tenant_id, build_id, from_family_code, to_family_code, dependency_kind)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_catalog_compiler_repository.py:1235 (source_outbox_seqs %s::bigint[])
CREATE TABLE IF NOT EXISTS public.supply_dirty_family_lowering_queue (
    tenant_id              uuid        NOT NULL,
    build_id               uuid        NOT NULL,
    family_code            text        NOT NULL,
    variant_partition_key  text        NOT NULL,
    dirty_gen              integer     NOT NULL DEFAULT 1,
    trigger_reason         text        NOT NULL,
    source_outbox_seqs     bigint[]    NOT NULL DEFAULT '{}'::bigint[],
    queue_status           text        NOT NULL DEFAULT 'PENDING',
    enqueued_at_utc        timestamptz NOT NULL DEFAULT now(),
    lowered_at_utc         timestamptz,
    last_error_detail      text,
    CONSTRAINT pk_supply_dirty_family_lowering_queue PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);
CREATE INDEX IF NOT EXISTS idx_supply_dirty_family_lowering_queue_pending
    ON public.supply_dirty_family_lowering_queue (tenant_id, build_id, family_code, variant_partition_key)
    WHERE queue_status = 'PENDING';

-- ===========================================================================
-- Lowered safety ASTs (one row per build/family/variant)
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1399
CREATE TABLE IF NOT EXISTS public.supply_compiled_pt_envelope_asts (
    tenant_id                  uuid        NOT NULL,
    build_id                   uuid        NOT NULL,
    family_code                text        NOT NULL,
    variant_partition_key      text        NOT NULL,
    has_unpinned_hydrotest     boolean     NOT NULL DEFAULT false,
    ratified_curve_count       integer     NOT NULL DEFAULT 0,
    lowered_envelope_ast_json  jsonb       NOT NULL,
    ast_sha256                 text        NOT NULL,
    compiled_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_compiled_pt_envelope_asts PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1428
CREATE TABLE IF NOT EXISTS public.supply_compiled_corrosion_asts (
    tenant_id                   uuid        NOT NULL,
    build_id                    uuid        NOT NULL,
    family_code                 text        NOT NULL,
    variant_partition_key       text        NOT NULL,
    ratified_source_count       integer     NOT NULL DEFAULT 0,
    lowered_corrosion_ast_json  jsonb       NOT NULL,
    ast_sha256                  text        NOT NULL,
    compiled_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_compiled_corrosion_asts PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1454
CREATE TABLE IF NOT EXISTS public.supply_compiled_clearance_asts (
    tenant_id                   uuid        NOT NULL,
    build_id                    uuid        NOT NULL,
    family_code                 text        NOT NULL,
    variant_partition_key       text        NOT NULL,
    dt04_completeness_verified  boolean     NOT NULL DEFAULT false,
    lowered_clearance_ast_json  jsonb       NOT NULL,
    ast_sha256                  text        NOT NULL,
    compiled_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_compiled_clearance_asts PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1478
CREATE TABLE IF NOT EXISTS public.supply_compiled_statutory_asts (
    tenant_id                   uuid        NOT NULL,
    build_id                    uuid        NOT NULL,
    family_code                 text        NOT NULL,
    variant_partition_key       text        NOT NULL,
    dt05_completeness_verified  boolean     NOT NULL DEFAULT false,
    lowered_statutory_ast_json  jsonb       NOT NULL,
    ast_sha256                  text        NOT NULL,
    compiled_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_compiled_statutory_asts PRIMARY KEY (tenant_id, build_id, family_code, variant_partition_key)
);

-- ===========================================================================
-- Safety IR (physics, fluids, clearance, statutory)
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1112 (anchor_id gets 'anc-ir' literal -> text)
CREATE TABLE IF NOT EXISTS public.supply_physics_ir_nodes (
    ir_node_id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                  uuid        NOT NULL,
    unit_sha256                text        NOT NULL,
    target_family_code         text        NOT NULL,
    variant_partition_key      text        NOT NULL,
    scope_tuple_key            text        NOT NULL,
    service_regime             text        NOT NULL,
    pressure_basis_kind        text        NOT NULL,
    thermal_zone               text        NOT NULL,
    regime_forbidden           boolean     NOT NULL DEFAULT false,
    p_min_bar_g                numeric,
    p_bound_bar_g              numeric,
    overpressure_hydro_bar_g   numeric,
    t_min_c                    numeric,
    t_max_c                    numeric,
    min_sg_at_op_temp          numeric,
    anchor_id                  text,
    source_filename            text,
    source_page_number         integer,
    bbox_bps_json              jsonb,
    hydrotest_queue_meta_json  jsonb       NOT NULL DEFAULT '{}'::jsonb,
    is_active_row              boolean     NOT NULL DEFAULT true,
    created_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_physics_ir_nodes_scope
        UNIQUE (tenant_id, target_family_code, variant_partition_key, scope_tuple_key, service_regime, thermal_zone, unit_sha256)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1171
CREATE TABLE IF NOT EXISTS public.supply_physics_ir_edges (
    ir_edge_id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    extraction_gen          integer     NOT NULL DEFAULT 1,
    unit_sha256             text        NOT NULL,
    from_family_code        text        NOT NULL,
    variant_partition_key   text        NOT NULL,
    slot_lexorank           text,
    option_token            text,
    edge_kind               text        NOT NULL,
    required_modifier_kind  text,
    modifier_regime_key     text,
    is_active_row           boolean     NOT NULL DEFAULT true,
    created_at_utc          timestamptz NOT NULL DEFAULT now()
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1193
CREATE TABLE IF NOT EXISTS public.supply_family_wetted_role_maps (
    role_map_id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                uuid        NOT NULL,
    family_code              text        NOT NULL,
    variant_partition_key    text        NOT NULL,
    wetted_role              text        NOT NULL,
    source_slot_lexorank     text,
    fixed_material_code      text,
    shield_code              text,
    liner_thickness_mm       numeric,
    substrate_material_code  text,
    created_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_family_wetted_role_maps UNIQUE (tenant_id, family_code, variant_partition_key, wetted_role)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1259 (external_chamber_siblings = list(...))
CREATE TABLE IF NOT EXISTS public.supply_family_insertion_envelopes (
    insertion_envelope_id      uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                  uuid        NOT NULL,
    family_code                text        NOT NULL,
    variant_partition_key      text        NOT NULL,
    series_option_scope        text        NOT NULL,
    wetted_option_scope        text        NOT NULL DEFAULT '*',
    mounting_topology          text        NOT NULL,
    insertion_direction        text,
    rigid_insertion_od_mm      numeric,
    folded_insertion_od_mm     numeric,
    min_radial_clearance_mm    numeric,
    max_nozzle_standoff_mm     numeric,
    min_fluid_sg_required      numeric,
    tw_internal_bore_id_mm     numeric,
    external_chamber_siblings  text[]      NOT NULL DEFAULT '{}'::text[],
    unit_sha256                text,
    created_at_utc             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_family_insertion_envelopes
        UNIQUE (tenant_id, family_code, variant_partition_key, series_option_scope, wetted_option_scope)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1228
CREATE TABLE IF NOT EXISTS public.supply_brochure_fluid_ir_claims (
    claim_id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    unit_sha256               text        NOT NULL,
    slice_authority_tier      text        NOT NULL,
    family_code               text        NOT NULL,
    variant_partition_key     text        NOT NULL,
    species_id                text        NOT NULL,
    wetted_role               text        NOT NULL,
    material_code             text        NOT NULL,
    conc_min_pct              numeric,
    conc_max_pct              numeric,
    t_min_c                   numeric,
    t_max_c                   numeric,
    claimed_verdict_state     text        NOT NULL,
    widens_normative_t3_veto  boolean     NOT NULL DEFAULT false,
    created_at_utc            timestamptz NOT NULL DEFAULT now()
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:371, cartridge_store/postgres_tenant_cartridge_registry_adapter.py:460
CREATE TABLE IF NOT EXISTS public.supply_chemical_species (
    tenant_id               uuid        NOT NULL,
    species_id              text        NOT NULL,
    canonical_name          text        NOT NULL,
    cas_registry_number     text,
    aliases_list            text[]      NOT NULL DEFAULT '{}'::text[],
    chemistry_regime_flags  text[]      NOT NULL DEFAULT '{}'::text[],
    created_at_utc          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_chemical_species PRIMARY KEY (tenant_id, species_id)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:446
CREATE TABLE IF NOT EXISTS public.supply_guarded_material_upgrade_edges (
    upgrade_edge_id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    wetted_role             text        NOT NULL,
    from_material_code      text        NOT NULL,
    to_material_code        text        NOT NULL,
    allowed_regime_flags    text[]      NOT NULL DEFAULT '{}'::text[],
    forbidden_regime_flags  text[]      NOT NULL DEFAULT '{}'::text[],
    step_cost_proxy_rank    integer     NOT NULL DEFAULT 1,
    created_at_utc          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_guarded_material_upgrade_edges
        UNIQUE (tenant_id, wetted_role, from_material_code, to_material_code)
);

-- ===========================================================================
-- Ratified normative packs
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:316
CREATE TABLE IF NOT EXISTS public.supply_normative_pt_curves (
    curve_id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    pack_code                 text        NOT NULL,
    standard_code             text        NOT NULL,
    rating_class_key          text        NOT NULL,
    material_group_key        text        NOT NULL,
    interpolation_mode        text        NOT NULL DEFAULT 'PIECEWISE_LINEAR',
    min_test_to_mawp_divisor  numeric     NOT NULL DEFAULT 1.500,
    p_min_bar_g               numeric     NOT NULL,
    t_min_c                   numeric     NOT NULL,
    t_max_c                   numeric     NOT NULL,
    knots_temp_press_json     jsonb       NOT NULL DEFAULT '[]'::jsonb,
    dataset_sha256            text        NOT NULL,
    bibliographic_citation    text        NOT NULL,
    ratified_by_oid           uuid,
    worm_governance_event_id  uuid,
    ed25519_ratification_sig  text,
    ratified_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_normative_pt_curves
        UNIQUE (tenant_id, standard_code, rating_class_key, material_group_key)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:391 (RETURNING normative_source_id)
CREATE TABLE IF NOT EXISTS public.supply_normative_corrosion_sources (
    normative_source_id       uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    source_code               text        NOT NULL,
    bibliographic_citation    text        NOT NULL,
    dataset_sha256            text        NOT NULL,
    ratified_by_entra_tid     uuid,
    ratified_by_entra_oid     uuid,
    ratified_role             text        NOT NULL DEFAULT 'SAFETY_APPROVER',
    worm_governance_event_id  uuid,
    ed25519_ratification_sig  text,
    ratified_at_utc           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_normative_corrosion_sources UNIQUE (tenant_id, source_code, dataset_sha256)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:413
CREATE TABLE IF NOT EXISTS public.supply_normative_isocorrosion_bands (
    band_id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    normative_source_id    uuid        NOT NULL,
    species_id             text        NOT NULL,
    material_code          text        NOT NULL,
    conc_min_pct           numeric     NOT NULL,
    conc_max_pct           numeric     NOT NULL,
    t_min_c                numeric     NOT NULL,
    t_max_c                numeric     NOT NULL,
    max_halide_ppm         numeric,
    max_h2s_partial_kpa    numeric,
    verdict_state          text        NOT NULL,
    degradation_mechanism  text,
    guard_code             text,
    section_citation_ref   text,
    created_at_utc         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_supply_normative_isocorrosion_bands_lookup
    ON public.supply_normative_isocorrosion_bands (tenant_id, species_id, material_code);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:472
CREATE TABLE IF NOT EXISTS public.supply_normative_flange_drillings (
    flange_drilling_id     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    norm_standard          text        NOT NULL,
    nominal_dn             integer     NOT NULL,
    nps_label              text,
    rating_or_table_code   text        NOT NULL,
    default_facing         text        NOT NULL,
    flange_od_mm           numeric     NOT NULL,
    pcd_mm                 numeric     NOT NULL,
    bolt_count             integer     NOT NULL,
    bolt_hole_dia_mm       numeric     NOT NULL,
    flange_thickness_mm    numeric,
    raised_face_height_mm  numeric,
    rtj_ring_number        text,
    standard_citation      text,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_normative_flange_drillings
        UNIQUE (tenant_id, norm_standard, nominal_dn, rating_or_table_code, default_facing)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:506
CREATE TABLE IF NOT EXISTS public.supply_normative_pipe_schedules (
    pipe_schedule_id   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          uuid        NOT NULL,
    pipe_standard      text        NOT NULL,
    nominal_dn         integer     NOT NULL,
    nps_label          text,
    schedule_code      text        NOT NULL,
    pipe_od_mm         numeric     NOT NULL,
    wall_thickness_mm  numeric     NOT NULL,
    standard_citation  text,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_normative_pipe_schedules UNIQUE (tenant_id, pipe_standard, nominal_dn, schedule_code)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:532
CREATE TABLE IF NOT EXISTS public.supply_normative_thread_specs (
    thread_spec_id     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          uuid        NOT NULL,
    thread_standard    text        NOT NULL,
    size_code          text        NOT NULL,
    nominal_dn         integer,
    is_tapered         boolean     NOT NULL DEFAULT false,
    flank_angle_deg    numeric,
    tpi_or_pitch_mm    numeric,
    major_od_mm        numeric,
    minor_clear_id_mm  numeric,
    standard_citation  text,
    created_at_utc     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_normative_thread_specs UNIQUE (tenant_id, thread_standard, size_code)
);

-- ===========================================================================
-- Statutory certificates + knowledge graph
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_rule_graph_adapter.py:333, pg_safety_compiler_repository.py:1023
-- chk_statutory_cert_sig_not_doubled_sha256: named in supply_migration_commutativity_contracts.py (060:435).
CREATE TABLE IF NOT EXISTS public.supply_statutory_cert_artifacts (
    cert_id                   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    cert_number               text        NOT NULL,
    jurisdiction_code         text        NOT NULL,
    issuing_notified_body     text        NOT NULL,
    valid_from_date           date        NOT NULL,
    valid_until_date          date,
    lifecycle_status          text        NOT NULL DEFAULT 'ACTIVE',
    covered_families          text[]      NOT NULL DEFAULT '{}'::text[],
    scope_summary             text,
    approved_by_entra_oid     uuid,
    worm_governance_event_id  uuid,
    ed25519_notary_sig        text,
    created_at_utc            timestamptz NOT NULL DEFAULT now(),
    updated_at_utc            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_statutory_cert_artifacts UNIQUE (tenant_id, jurisdiction_code, cert_number),
    CONSTRAINT chk_statutory_cert_sig_not_doubled_sha256 CHECK (
        ed25519_notary_sig IS NULL
        OR length(ed25519_notary_sig) <> 128
        OR substr(ed25519_notary_sig, 1, 64) <> substr(ed25519_notary_sig, 65, 64)
    )
);
CREATE INDEX IF NOT EXISTS idx_supply_statutory_cert_artifacts_families
    ON public.supply_statutory_cert_artifacts USING gin (covered_families);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:1309, pg_rule_graph_adapter.py:216 (lookup by cert_id)
CREATE TABLE IF NOT EXISTS public.supply_statutory_grant_hyperedges (
    grant_hyperedge_id        uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    cert_id                   uuid,
    evidence_tier             text        NOT NULL,
    family_code               text        NOT NULL,
    variant_partition_key     text        NOT NULL,
    equipment_ignition_class  text,
    jurisdiction_code         text        NOT NULL,
    atmosphere_medium         text,
    granted_epl_zone          text,
    granted_ignition_group    text,
    granted_temp_class        text,
    protection_concept        text,
    cert_amb_min_c            numeric,
    cert_amb_max_c            numeric,
    cert_process_neck_max_c   numeric,
    self_heating_rise_k       numeric,
    unit_sha256               text,
    created_at_utc            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_supply_statutory_grant_hyperedges_cert
    ON public.supply_statutory_grant_hyperedges (tenant_id, cert_id);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:561, pg_rule_graph_adapter.py:323
CREATE TABLE IF NOT EXISTS public.supply_statutory_kg_nodes (
    tenant_id                   uuid        NOT NULL,
    kg_node_id                  text        NOT NULL,
    node_kind                   text        NOT NULL,
    display_label               text        NOT NULL,
    net_surface_temp_ceiling_c  numeric,
    dominance_rank              integer     NOT NULL DEFAULT 1,
    created_at_utc              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_supply_statutory_kg_nodes PRIMARY KEY (tenant_id, kg_node_id)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_safety_compiler_repository.py:583, pg_rule_graph_adapter.py:123 (recursive closure on source_node_id/edge_predicate)
CREATE TABLE IF NOT EXISTS public.supply_statutory_kg_edges (
    kg_edge_id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               uuid        NOT NULL,
    source_node_id          text        NOT NULL,
    edge_predicate          text        NOT NULL,
    target_node_id          text        NOT NULL,
    standard_or_anchor_ref  text,
    created_at_utc          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_statutory_kg_edges UNIQUE (tenant_id, source_node_id, edge_predicate, target_node_id)
);

-- ===========================================================================
-- Precedent miner, eval split, canary (018..021)
-- ===========================================================================

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:166
-- chk_supply_eval_split_manifest_canonical_blob_uri (060:239) not reconstructed: its pattern is not in the code.
CREATE TABLE IF NOT EXISTS public.supply_eval_split_manifest (
    manifest_row_id        uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id              uuid        NOT NULL,
    canonical_case_id      text        NOT NULL,
    eval_partition         text        NOT NULL,
    stratification_bucket  text        NOT NULL DEFAULT 'GENERAL',
    blob_container_name    text        NOT NULL,
    blob_uri               text        NOT NULL,
    file_sha256            text        NOT NULL,
    manifest_seed_sha256   text        NOT NULL,
    created_at_utc         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_eval_split_manifest_case UNIQUE (tenant_id, canonical_case_id)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:266 (WORM: trg_guard_supply_precedent_mining_runs_worm)
CREATE TABLE IF NOT EXISTS public.supply_precedent_mining_runs (
    mining_run_id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                     uuid        NOT NULL,
    build_id                      uuid,
    split_manifest_sha256         text        NOT NULL,
    inspected_dev55_case_ids      text[]      NOT NULL DEFAULT '{}'::text[],
    inspected_live_exogenous_ids  text[]      NOT NULL DEFAULT '{}'::text[],
    blocked_non_dev_attempts      integer     NOT NULL DEFAULT 0,
    holdout_bytes_read            bigint      NOT NULL DEFAULT 0,
    staged_dialect_count          integer     NOT NULL DEFAULT 0,
    brochure_gap_count            integer     NOT NULL DEFAULT 0,
    purged_legacy_synonym_count   integer     NOT NULL DEFAULT 0,
    run_jcs_sha256                text        NOT NULL,
    worm_governance_event_id      uuid,
    created_at_utc                timestamptz NOT NULL DEFAULT now()
);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:293
CREATE TABLE IF NOT EXISTS public.supply_staged_dialect_candidates (
    dialect_candidate_id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                      uuid        NOT NULL,
    mining_run_id                  uuid        NOT NULL,
    source_alias_phrase            text        NOT NULL,
    target_canonical_concept_id    text        NOT NULL,
    target_namespace               text        NOT NULL,
    proposed_fidelity_alpha        numeric     NOT NULL,
    supporting_exogenous_case_ids  text[]      NOT NULL DEFAULT '{}'::text[],
    distinct_case_count            integer     NOT NULL DEFAULT 1,
    review_status                  text        NOT NULL DEFAULT 'STAGED_AWAITING_STEWARD',
    ratified_by_entra_oid          uuid,
    review_rationale               text,
    worm_governance_event_id       uuid,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_staged_dialect_candidates UNIQUE (tenant_id, source_alias_phrase, target_namespace)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:322
CREATE TABLE IF NOT EXISTS public.supply_brochure_gap_tickets (
    gap_ticket_id                    uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                        uuid        NOT NULL,
    mining_run_id                    uuid        NOT NULL,
    exogenous_case_id                text        NOT NULL,
    inferred_family_code             text        NOT NULL,
    unmatched_historical_model_code  text        NOT NULL,
    missing_token_or_pattern         text        NOT NULL,
    resolution_disposition           text        NOT NULL DEFAULT 'OPEN_INSPECT_BROCHURE',
    resolved_by_entra_oid            uuid,
    resolution_note                  text,
    worm_governance_event_id         uuid,
    created_at_utc                   timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_supply_brochure_gap_tickets
        UNIQUE (tenant_id, exogenous_case_id, unmatched_historical_model_code, missing_token_or_pattern)
);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:545 (WORM: trg_guard_supply_canary_receipts_worm)
CREATE TABLE IF NOT EXISTS public.supply_canary_promotion_receipts (
    canary_receipt_id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                     uuid        NOT NULL,
    candidate_build_id            uuid        NOT NULL,
    baseline_epoch_id             uuid,
    canary_mode                   text        NOT NULL,
    is_emergency_hotfix           boolean     NOT NULL DEFAULT false,
    dev55_case_count              integer     NOT NULL DEFAULT 0,
    dev55_baseline_score_bps      integer     NOT NULL DEFAULT 0,
    dev55_candidate_score_bps     integer     NOT NULL DEFAULT 0,
    dev55_delta_bps               integer     NOT NULL DEFAULT 0,
    dev55_item_diffs_json         jsonb       NOT NULL DEFAULT '[]'::jsonb,
    holdout30_case_count          integer     NOT NULL DEFAULT 0,
    masked_holdout_baseline_bps   integer     NOT NULL DEFAULT 0,
    masked_holdout_candidate_bps  integer     NOT NULL DEFAULT 0,
    masked_holdout_delta_bps      integer     NOT NULL DEFAULT 0,
    candidate_safety_violations   integer     NOT NULL DEFAULT 0,
    gate_passed                   boolean     NOT NULL,
    block_reasons                 text[]      NOT NULL DEFAULT '{}'::text[],
    duration_ms                   bigint      NOT NULL DEFAULT 0,
    billed_micro_inr              bigint      NOT NULL DEFAULT 0,
    receipt_jcs_sha256            text        NOT NULL,
    worm_governance_event_id      uuid,
    evaluated_at_utc              timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_supply_canary_promotion_receipts_latest
    ON public.supply_canary_promotion_receipts (tenant_id, candidate_build_id, evaluated_at_utc DESC);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:782
-- auth modes: _ALLOWED_CANARY_REQUEST_AUTH_MODES (same file:47); sig CHECK name from 060:436.
CREATE TABLE IF NOT EXISTS public.supply_canary_eval_requests (
    request_id                     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                      uuid        NOT NULL,
    candidate_build_id             uuid        NOT NULL,
    candidate_merkle_root_sha256   text        NOT NULL,
    canary_mode                    text        NOT NULL,
    is_emergency_hotfix            boolean     NOT NULL DEFAULT false,
    hotfix_target_family           text,
    lane3_continuation_json        jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status                         text        NOT NULL DEFAULT 'PENDING',
    requested_by_entra_tid         uuid        NOT NULL,
    requested_by_entra_oid         uuid        NOT NULL,
    requested_by_display_snapshot  text        NOT NULL,
    requested_roles_exercised      text[]      NOT NULL DEFAULT '{}'::text[],
    requested_token_uti            text        NOT NULL,
    requested_auth_mode            text        NOT NULL,
    request_notary_key_id          text        NOT NULL,
    request_attribution_sig_hex    text        NOT NULL,
    created_at_utc                 timestamptz NOT NULL DEFAULT now(),
    updated_at_utc                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_canary_req_auth_mode CHECK (
        requested_auth_mode IN ('ENTRA_OIDC_V2', 'EPHEMERAL_OIDC_RS256', 'LOCAL_DEV_RS256_MOCK')
    ),
    CONSTRAINT chk_canary_req_sig_not_doubled_sha256 CHECK (
        length(request_attribution_sig_hex) <> 128
        OR substr(request_attribution_sig_hex, 1, 64) <> substr(request_attribution_sig_hex, 65, 64)
    )
);
CREATE INDEX IF NOT EXISTS idx_supply_canary_eval_requests_pending
    ON public.supply_canary_eval_requests (tenant_id, created_at_utc)
    WHERE status = 'PENDING';

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:905 (WORM: trg_guard_supply_anchor_shift_rebase_worm)
CREATE TABLE IF NOT EXISTS public.supply_anchor_shift_rebase_receipts (
    rebase_receipt_id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                 uuid        NOT NULL,
    family_code               text        NOT NULL,
    prior_artifact_id         uuid,
    new_artifact_id           uuid        NOT NULL,
    rebased_anchor_count      integer     NOT NULL DEFAULT 0,
    unchanged_unit_sha_count  integer     NOT NULL DEFAULT 0,
    dirty_changed_unit_count  integer     NOT NULL DEFAULT 0,
    ocr_spend_micro_inr       bigint      NOT NULL DEFAULT 0,
    elapsed_ms                bigint      NOT NULL DEFAULT 0,
    receipt_jcs_sha256        text        NOT NULL,
    created_at_utc            timestamptz NOT NULL DEFAULT now()
);

-- evidence: src/adapters/driven/catalog_compiler/pg_precedent_canary_repository.py:713, cartridge_store/pg_partition_retrieval_adapter.py:187 (partition insert columns), :486 (reads)
-- Regime 6: LIST-partitioned by cartridge_epoch_sha. Partitions cartridge_lexical_synonyms_p_<sha[:24]> are
-- created/attached by G's stage/finalize/attach_regime6_epoch_partition functions. No default partition (attach must be zero-scan).
CREATE TABLE IF NOT EXISTS public.cartridge_lexical_synonyms (
    synonym_id           uuid        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id            uuid        NOT NULL,
    epoch_id             uuid        NOT NULL,
    cartridge_epoch_sha  text        NOT NULL,
    namespace_kind       text        NOT NULL,
    raw_alias            text        NOT NULL,
    canonical_term       text        NOT NULL,
    target_family_code   text,
    fidelity_bps         integer     NOT NULL,
    provenance_source    text        NOT NULL,
    cousin_fanout_count  integer     NOT NULL DEFAULT 1,
    source_anchor_id     uuid,
    is_steward_pinned    boolean     NOT NULL DEFAULT false,
    created_at_utc       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_cartridge_lexical_synonyms PRIMARY KEY (cartridge_epoch_sha, synonym_id),
    CONSTRAINT uq_cartridge_lexical_synonyms_alias UNIQUE (cartridge_epoch_sha, tenant_id, namespace_kind, raw_alias)
) PARTITION BY LIST (cartridge_epoch_sha);

-- ===========================================================================
-- WORM guards (append-only receipts). Function names from supply_sql_closure_contracts.py:313-315.
-- ===========================================================================

CREATE OR REPLACE FUNCTION public.trg_guard_supply_precedent_mining_runs_worm()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'WORM_VIOLATION: % on supply_precedent_mining_runs is forbidden', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

CREATE OR REPLACE FUNCTION public.trg_guard_supply_canary_receipts_worm()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'WORM_VIOLATION: % on supply_canary_promotion_receipts is forbidden', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

CREATE OR REPLACE FUNCTION public.trg_guard_supply_anchor_shift_rebase_worm()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'WORM_VIOLATION: % on supply_anchor_shift_rebase_receipts is forbidden', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

DROP TRIGGER IF EXISTS trg_supply_precedent_mining_runs_worm ON public.supply_precedent_mining_runs;
CREATE TRIGGER trg_supply_precedent_mining_runs_worm
    BEFORE UPDATE OR DELETE ON public.supply_precedent_mining_runs
    FOR EACH ROW EXECUTE FUNCTION public.trg_guard_supply_precedent_mining_runs_worm();
DROP TRIGGER IF EXISTS trg_supply_precedent_mining_runs_worm_truncate ON public.supply_precedent_mining_runs;
CREATE TRIGGER trg_supply_precedent_mining_runs_worm_truncate
    BEFORE TRUNCATE ON public.supply_precedent_mining_runs
    FOR EACH STATEMENT EXECUTE FUNCTION public.trg_guard_supply_precedent_mining_runs_worm();

DROP TRIGGER IF EXISTS trg_supply_canary_promotion_receipts_worm ON public.supply_canary_promotion_receipts;
CREATE TRIGGER trg_supply_canary_promotion_receipts_worm
    BEFORE UPDATE OR DELETE ON public.supply_canary_promotion_receipts
    FOR EACH ROW EXECUTE FUNCTION public.trg_guard_supply_canary_receipts_worm();
DROP TRIGGER IF EXISTS trg_supply_canary_promotion_receipts_worm_truncate ON public.supply_canary_promotion_receipts;
CREATE TRIGGER trg_supply_canary_promotion_receipts_worm_truncate
    BEFORE TRUNCATE ON public.supply_canary_promotion_receipts
    FOR EACH STATEMENT EXECUTE FUNCTION public.trg_guard_supply_canary_receipts_worm();

DROP TRIGGER IF EXISTS trg_supply_anchor_shift_rebase_receipts_worm ON public.supply_anchor_shift_rebase_receipts;
CREATE TRIGGER trg_supply_anchor_shift_rebase_receipts_worm
    BEFORE UPDATE OR DELETE ON public.supply_anchor_shift_rebase_receipts
    FOR EACH ROW EXECUTE FUNCTION public.trg_guard_supply_anchor_shift_rebase_worm();
DROP TRIGGER IF EXISTS trg_supply_anchor_shift_rebase_receipts_worm_truncate ON public.supply_anchor_shift_rebase_receipts;
CREATE TRIGGER trg_supply_anchor_shift_rebase_receipts_worm_truncate
    BEFORE TRUNCATE ON public.supply_anchor_shift_rebase_receipts
    FOR EACH STATEMENT EXECUTE FUNCTION public.trg_guard_supply_anchor_shift_rebase_worm();


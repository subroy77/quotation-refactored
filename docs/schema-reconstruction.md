# Database schema reconstruction

The original migrations 001–071 were missing from this copy of the project. Migrations
`001`–`009` in `migrations/` were rebuilt on 2026-12-19 from the SQL the application runs. They are
not the originals.

## How it was rebuilt and checked

1. Every SQL statement in `src/`, `sidecars/` and `clients/` was extracted: 1,047 statements, 68 built
   with f-strings.
2. Tables were split into six areas plus one for database-wide objects. Each area's columns, types,
   keys and constraints were inferred from the queries and from the Python around them: values bound,
   rows read back, errors caught. The kernel contract files that record facts about the lost
   migrations were used too: `supply_sql_closure_contracts.py` and
   `supply_migration_commutativity_contracts.py`.
3. The project's own migrator (`python -m src.adapters.driven.db.migrate`) applies 001–009 and then the
   existing 072–074 to an empty Postgres 16. A second run applies nothing.
4. Every static statement was compiled (`PREPARE`) against the migrated database. 949 of 956 compile.
   None of the remaining 7 is a schema problem:
   - 3 are the on-site sync client's SQLite statements.
   - 3 are fragments of one query that only compile inside their surrounding CTE.
   - 1 is `LEAST(%s, %s)`, whose parameter types are only known at runtime.

## What compiling cannot prove

Compiling proves that every table, column, function and conflict target the code names exists with a
compatible type. It does not prove:
- that a column's exact type matches the original;
- that CHECK constraints accept every value the code writes;
- that the database functions behave like the originals.

These show up only when the workflows run. Each area's open questions follow, as written during the
rebuild.

## Known gaps

- `workflow_mutation_diffs` and `workflow_trace_worm_links` were filled by database triggers in the
  lost 066 migration. They are not rebuilt, so the trace X-Ray shows no diffs or WORM links.
- The business rules inside `commit_verified_copilot_turn` are reconstructed from its callers and
  docstrings (see section G). Treat them as the least certain part of the schema.
- The security posture probe reports a failure locally because the `pgaudit` extension is not installed.


## Catalog ingestion (migration 002)

### A_catalog_ingestion: notes

**Not tables:** `j` is an alias (supply_ingestion_jobs / platform_fenced_jobs, plus a UNION subquery in pg_cohort_barrier_repository.py:322). `ready_base` is a CTE in pg_corpus_triage_repository.py:1992, prepended to queries at 2059/2089/2103. Neither is created.

**Validator:** the official `validate.py` reports cascades ("prepared statement _v already exists" / "_pg3_1 does not exist"). These come from psycopg auto-prepare clashing with `DEALLOCATE ALL` after the first real failure. A private copy run with `prepare_threshold=None` gave:
- 132 OK / 27 failed. 24 failures are `supply_job_progress_seq` missing (a G-owned sequence) and 3 are the `ready_base` CTE fragments.
- With the sequence present, 156 OK / 3 failed (only `ready_base`). The CTE-joined queries at 2059 and 2103 compile. At 2089 the extractor dropped the dynamic `filter_where`.

**Needs from G / other areas (runtime only; this file loads without them):**
- Sequence `public.supply_job_progress_seq`, used by every UPDATE here. My three `trg_*_progress_seq` BEFORE INSERT triggers also use it to fill `progress_seq` on supply_ingestion_jobs, supply_upload_batches and platform_fenced_jobs. Every INSERT leaves `progress_seq` out, but the code reads it back with `int()`. If G prefers `DEFAULT nextval(...)`, drop my triggers.
- Function `public.supply_post_dml_wal_lsn()`, called after DML in the optical, triage and discovery repos.
- Tables `notary_public_keys` (key_id is text here) and `supply_cartridge_epochs`.
- WORM: closure contracts list supply_steward_triage_pins, supply_batch_manifest_pins and supply_coordinate_anchors under `SUPPLY_PRE_054_WORM_TRUNCATE_TABLES`, guarded by `public.trg_forbid_worm_mutation()` (G-owned, not written). Anchors must allow UPDATE (`is_active_anchor` flips and upserts), so guard only TRUNCATE there. supply_advisory_audit_events is documented as append-only WORM. No code catches a WORM rejection.
- Possible CHECK `unit_indices` strictly increasing via G's `supply_is_strictly_increasing_smallint_array(smallint[])` on supply_source_slices. Not added.
- RLS on all tables: the code runs under `quotation_app_runtime` with tenant GUCs. There is a `to_regclass('public.tenants')` lookup.

**Low-confidence choices:**
- Seven 064 blob-URI CHECKs (names from supply_migration_commutativity_contracts.py:1117-1123) are hand-translated to POSIX ARE, including the tenant-UUID segment match. If local blob URIs ever differ (for example a flat `blob://supply-sources-sanitized/<sha64>` copied into `sanitized_blob_uri` by pg_catalog_ingestion_repository.py:651), these checks are the first to drop.
- Generated columns:
  - `supply_page_extraction_cache.extractor_version = engine_fingerprint||'|norm-v'||normalizer_version`. It is never inserted but is compared to `active_extractor_version` (ingestion_drain_handlers.py:849).
  - `supply_source_slices.unit_start/unit_end` = first/last of `unit_indices`. Returned by INSERT but never inserted.
- Defaults:
  - `active_extraction_gen` 1 (the wire default is 0; the guild path uses `max(1, gen)`).
  - `active_extractor_version` 'pending-stage-w4'.
  - `max_attempts` 3 (`LeaseFencePolicy.default_max_attempts`).
  - `reextract_mode` 'NONE_SKIP_DUPLICATE'.
- Types:
  - smallint for `extraction_gen` / `unit_index`, from the `smallint[]` casts and the lexorank lock function signature.
  - char(64) for sha256 columns, char(128) for `ed25519_sig_hex` (the code trims them).
  - pg_lsn for `committed_wal_lsn`.
  - `block_lexorank` is text with COLLATE "C" for byte ordering.
- Closed-set CHECKs come from code enums. I left out `artifact_status`, `session_status` and `resolution_kind`: the full sets are not defined in code.
- No unique on supply_batch_manifest_pins(tenant_id, batch_id). The code looks one up per batch before inserting, so one per batch is likely.
- `supply_optical_policy_profiles` / `supply_optical_lexical_rules` are read-only in code. Columns are NOT NULL, positional `int()`; an empty table means the code falls back to its defaults.
- No foreign keys: there are no deletes and no FK-violation handling in this area.


## Catalog compiler and safety (migration 003)

### B_catalog_compiler_safety notes

Validator: `compiled OK: 179 | failed: 2 | parameter-type-only: 0`. Both failures depend on other areas:
- `pg_catalog_compiler_repository.py:1298` uses `nextval('supply_outbox_lease_token_seq')` explicitly (not as a
  column default), so `lease_token` has no default. **G must create `supply_outbox_lease_token_seq`.**
- `pg_safety_compiler_repository.py:632` reads `v_supply_physics_steward_overlays`. It is a real view (not a CTE)
  over area C's `supply_steward_curation_overlays`. I create it in my `-- FOREIGN KEYS` section inside a DO block
  that runs only if the overlays table exists (that section runs after all areas' tables in ALL mode). Tested
  against a stub overlays table: the code's SELECT compiles. Mapping is inferred from the writer at :727:
  `overlay_domain='PHYSICS_DIVISOR_AND_BOUND_PIN'`, `scope_tuple_key = target_field_path` minus the
  `hydrotest_divisor:` prefix, `ratified_by_steward_oid = steward_oid`. Created `security_invoker, security_barrier`
  so C's RLS applies; G should REVOKE writes (SUPPLY_UPDATABLE_VIEWS_LOCKDOWN). Needs C to have the overlay columns
  `test_to_mawp_divisor, override_p_max_bar_g, override_t_max_c, premise_bbox_sha256, steward_oid, steward_pin_id, rebase_state`.
  Note: `pg_catalog_compiler_repository.py:522` compares `o.target_field_path = p.scope_tuple_key` directly (no prefix
  stripping), which looks like a code bug and not a schema issue.

#### Sequences / functions / roles expected from G
- `supply_transactional_outbox.outbox_seq` is `bigserial`. That creates `supply_transactional_outbox_outbox_seq_seq`,
  the exact name in SUPPLY_PRE_039_PUBLIC_REVOKE_SEQUENCES, so G must not create that sequence separately.
- Regime 6: `cartridge_lexical_synonyms` is `PARTITION BY LIST (cartridge_epoch_sha)` (pg_partition_retrieval_adapter.py
  "LIST (cartridge_epoch_sha) partitions"). G owns `stage_detached_regime6_epoch_tables`, `finalize_...`,
  `attach_regime6_epoch_partition`, `prepare_sealed_regime6_staging_for_tenant`, which build `cartridge_lexical_synonyms_p_<sha[:24]>`
  plus the PK, UNIQUE, and GIN/trgm indexes. Staging tables must match the parent: PK `(cartridge_epoch_sha, synonym_id)` and UNIQUE
  `(cartridge_epoch_sha, tenant_id, namespace_kind, raw_alias)`. The precedent miner's ON CONFLICT needs that UNIQUE. I added no
  DEFAULT partition, because one would block zero-scan ATTACH. So inserting for an epoch sha with no partition fails, as the design intends.
- `supply_post_dml_wal_lsn()` (called after canary/rebase inserts), RLS policies, GRANT/REVOKE (inbox UPDATE/DELETE
  revoke per "002.sql", DELETE revoked on conflict tickets/oem rows, canary chiral writes) are all G's.
- WORM: I define the table-specific trigger functions named in the contracts (`trg_guard_supply_precedent_mining_runs_worm`,
  `trg_guard_supply_canary_receipts_worm`, `trg_guard_supply_anchor_shift_rebase_worm`) with pinned search_path, plus
  row UPDATE/DELETE and statement TRUNCATE triggers. G should not redefine them. The `supply_consumer_inbox` TRUNCATE guard
  (SUPPLY_PRE_054_WORM_TRUNCATE_TABLES, via the shared `trg_forbid_worm_mutation()`) is left to G.

#### Low-confidence choices
- sha256 columns (`event_idempotency_key`, `receipt_jcs_sha256`, `file_sha256`, `cartridge_epoch_sha` ...) are read with
  `trim()`, which hints the originals were CHAR(64). I used `text` per the brief. trim() is harmless on text.
- `supply_physics_ir_nodes.anchor_id` is `text` (code writes literals 'anc-ir' / 'anc-hydro'), not uuid.
- `chk_supply_eval_split_manifest_canonical_blob_uri` (060:239) is omitted because its regex isn't in the code. The code's default URI is
  `blob://<container>/<tenant>/<case>.json`.
- The sig CHECKs `chk_statutory_cert_sig_not_doubled_sha256` / `chk_canary_req_sig_not_doubled_sha256` only reject
  128-hex values whose halves are equal (mirrors assert_non_forged_ed25519_sig_hex). The 060 originals may be stricter.
- `chk_canary_req_auth_mode` comes from `_ALLOWED_CANARY_REQUEST_AUTH_MODES`. No other CHECKs were added: build_state,
  disposition, queue_status and outbox status values are open sets in the code (e.g. HOLD_BACK_PRIOR_EPOCH).
- `supply_compilation_builds` also has UNIQUE (tenant_id, build_id), for C's composite FK from supply_template_pack_bindings
  ("053 FK verified"). C should add that FK itself.
- `supply_statutory_grant_hyperedges.cert_id` is never written by the code but is queried, so it is nullable. `supply_compiled_oem_matrices`
  `country_of_origin_iso2` / `origin_classification` are only read (by technical sourcing), so they are nullable.
- `supply_canary_eval_requests` is only INSERTed (status 'PENDING'). No consumer SQL was found, so `updated_at_utc` is speculative.
- No FKs: no cascade or FK-violation handling exists in this area's code.


## Catalog epochs, studio, guild (migration 004)

### C_epoch_studio_guild: notes

All 48 assigned names are real objects (no CTEs/aliases). 47 are tables; `supply_manual_quote_drafts` is a view
(the only use is `SELECT COUNT(*) ... WHERE tenant_id` for the studio overview; no writes anywhere). I made it a view
over `supply_manual_and_sandbox_quote_drafts`. Low confidence. It might have been a legacy table.
Validator: compiled OK 191, failed 0. The file runs twice cleanly. A LIKE-created child partition attaches, gets the HNSW/GIN indexes, and FTS works.

#### Regime 6 partitions (for G: `prepare_sealed_regime6_staging_for_tenant` and friends)
- `cartridge_retrieval_chunks` is `PARTITION BY LIST (cartridge_epoch_sha)`, `cartridge_epoch_sha char(64)`.
  PK `(cartridge_epoch_sha, chunk_id)`. `search_tsv` is a STORED generated column (`to_tsvector('simple', title||' '||text)`).
  The parent has a btree on (tenant_id, sha, family_code, facet_kind), a GIN index on search_tsv and an HNSW index (vector_cosine_ops). There is no DEFAULT partition.
- Child name: `cartridge_retrieval_chunks_p_<lower(sha)[1:24]>`, synonyms `cartridge_lexical_synonyms_p_<same>`
  (the code checks them with the regex `..._p_[0-9a-f]{24}`; migrate.py:419 and pg_partition_retrieval_adapter.py:124 build the same names).
- `prepare_sealed_regime6_staging_for_tenant(p_tenant uuid, p_sha char(64)) RETURNS TABLE(chunks_partition_name text,
  synonyms_partition_name text)`. It is called inside the seal tx after the new supply_cartridge_epochs row exists. It must create both
  DETACHED tables (e.g. `CREATE TABLE ... (LIKE parent INCLUDING DEFAULTS INCLUDING GENERATED INCLUDING CONSTRAINTS)`.
  INCLUDING GENERATED is required, or the attach fails on search_tsv). It must enable+FORCE RLS on them and return the two bare names.
  If it returns other names, the code falls back to INSERTing into the parents. With no default partition that would fail.
- Then the code INSERTs (`chunk_id, tenant_id, epoch_id, cartridge_epoch_sha, family_code, variant_partition_key, facet_kind,
  chunk_title, chunk_text, embedding_space_id, embedding_vector, metadata_json`, ON CONFLICT DO NOTHING) into the child.
  Next, `finalize_and_attach_sealed_regime6_for_tenant(uuid, char(64))` must add a validated `CHECK (cartridge_epoch_sha = '<sha>')`, build
  the indexes, and `ATTACH PARTITION ... FOR VALUES IN ('<sha>')` for both tables. It returns one value, the WAL LSN (the code reads `fin_row[0]` as text).
- The hydrator path (pg_partition_retrieval_adapter.py:183-259) does the same through `stage_detached_regime6_epoch_tables(char(64))`,
  `finalize_detached_regime6_epoch_tables(char(64))` and `attach_regime6_epoch_partition(char(64))`, with the GUC `app.current_tenant_id` set.
- The contract (`preserves_no_action_parent_fk_parity`) hints that the parents once had NO ACTION FKs (e.g. epoch_id ->
  supply_cartridge_epochs). I added none, because no code depends on them. If G adds one, the staging tables need the same FK.
- The synonyms parent is B's. It needs the same LIST key, the char(64) sha and the same child naming.

#### Constraints taken from the kernel contracts
- The P-53 currency CHECKs (canonical regex, `!~*`, jsonb columns compared as `::text`) are `chk_qss10_no_currency_in_{fam_hook,mat_hook,slot_hooks}`,
  `chk_compiled_cad_zero_currency`, `chk_overlay_zero_v1_currency_val` and `chk_q_ss_25_zero_v1_currency`.
- The anti-doubled-SHA256 signature CHECKs (`left(sig,64) <> substr(sig,65)`) are on the overlays (2), the promotion seals (2), the cosigns and the envelope approvals.
- I wrote the 073 column and its CHECK into `supply_epoch_safety_cosigns` (char(64)). Re-running 073 does nothing.
- Not written: `chk_active_safety_overlay_requires_distinct_safety_approver`. Its predicate is unknown, and pg_safety_compiler_repository inserts
  ACTIVE safety overlays with no countersigner. `chk_market_lens_binding_code_canonical` and the 064 blob-URI CHECKs
  (`chk_seps_*`, `chk_ssgsc_*`, `chk_smsqd_*`, `chk_ssrar_*`) are also missing because their regexes are not in the code.
- CHECKs on closed sets: governance proposal status/kind (from the _KIND_TO_SQL/_STATUS_TO_SQL maps) and normative draft status.

#### Low-confidence choices
- `supply_compiler_diagnostic_proposals.proposed_payload_json` is **text**. The reader calls `json.loads(str(value))`, which breaks on a jsonb dict.
  This table, `supply_family_parametric_guards` and `partner_scoped_lexical_aliases` have no INSERT in the code, so their columns are inferred.
- `supply_pending_lane2_epoch_proposals.candidate_epoch_id` is text, because the code writes 'EPOCH-CANDIDATE'.
- Lists bound from Python are text[] (roles_exercised, distinct_project_ids, offer_deviation_clauses, detected_anchor_slots...).
- The extra uniques the code implies are: one active epoch per tenant (partial), the invited-features key, the legacy-mapping key (COALESCE expression,
  so the seed's bare ON CONFLICT DO NOTHING works), and releases unique on (tenant, vertical_slug, pack_semver).
- `supply_epoch_promotion_seals.activation_seq` is an identity column, so its sequence is named `supply_epoch_promotion_seals_activation_seq_seq` (G revokes on it).

#### For G / other areas
- Trigger functions named in the contracts are G's: `trg_guard_supply_cartridge_epochs_immutability`, `trg_forbid_sealed_template_pack_mutation`
  (rows with cartridge_epoch_sha NOT NULL) and `trg_forbid_worm_mutation` (TRUNCATE guard on supply_cartridge_epochs, supply_output_template_assets,
  supply_template_pack_bindings, supply_family_safety_envelope_approvals, supply_epoch_promotion_seals). I attached no triggers. The code UPDATEs
  active_flag/revocation_mode on epochs and upserts envelope approvals, so the guards must allow those writes.
- RLS policy names expected: `rls_supply_epoch_safety_cosigns` and `rls_supply_pending_lane2_proposals`. The partner aliases read the GUC `app.current_partner_profile_id`.
- I added no FK. `supply_catalog_feedback_notes.source_case_uuid` is checked against `demand_quote_cases` before INSERT, which hints at an FK there.
- Views not assigned to anyone here: `v_supply_corrosion_steward_overlays`, `v_supply_physics_steward_overlays`, `v_active_physics_divisor_and_bound_overlays`
  (over supply_steward_curation_overlays).


## Quotation core (migration 005)

### D_demand_quote_core: notes

All 38 assigned tables are real tables (the empty-string entry was ignored; no CTEs or aliases in the list). Validator: 188 compiled OK. The 4 failures are G's functions (`commit_verified_copilot_turn` x2, `prepare_sealed_regime6_staging_for_tenant`, `probe_pg_audit_posture_ro`). I PREPAREd all 8 dynamic statements by hand with their holes filled in, and they all compile.

#### What G's `public.commit_verified_copilot_turn(...)` must do (callers: postgres_quote_case_repository.py:920, :1141)
- **Parameters (29, in this order).** Casts are as the code sends them; "untyped" means the call has no cast, so type it as text.
  - 1-6: tenant uuid, quote_case uuid, revision_label text, expected_v_live integer[7], expected_turn_seq bigint, expected_preemption_epoch integer.
  - 7-12: next_v_live integer[7], next_turn_status text, prose_gate_status text, is_frozen_issuance boolean, client_view_lsn pg_lsn (NULL unless frozen), mutated_spec_group_ids text[].
  - 13-17: inline_glassbox_json jsonb (NULL when overflowed), overflow_claim_blob_uri text, overflow_claim_sha256 (untyped), turn payload sha256 (untyped: the sub_aggregate_digest, or snapshot_sha256 when frozen), saga_generation integer.
  - 18-22: worm_entry_kind text, proposer_auth_mode text, notary_key_id text, notary_ed25519_sig_hex (untyped), expected_prev_worm_sha256 (untyped, nullable).
  - 23-26: frozen_10tuple_payload jsonb (NULL unless frozen), outbox_event_type text (nullable), outbox_payload_json jsonb, idempotency_key text (NULL for turns, required for frozen).
  - 27-29: event_archive_blob_uri text, event_archive_sha256 (untyped), last_processed_signal_seq bigint.
- **Returns** one row `(committed boolean, conflict_code text, committed_turn_seq <int, NOT NULL even on conflict>, committed_wal_lsn pg_lsn)`. `conflict_code='IDEMPOTENT_REPLAY'` marks a replay, and `'REVISION_ALREADY_FROZEN'` is checked on issuance. SQLSTATE P0002 means the revision is missing, 22023/22001 are bad input, and 42501 is permission. The port docstring (demand_quote_case_repository_port.py:206) says the function validates `next_lifecycle_stage` from the outbox payload against the 030 allowlist and rejects S8 when not frozen. It then strips `cognitive_frame_pin` and `next_lifecycle_stage` before inserting the outbox row.
- **Rows the function must write.** After a commit, the code reads each of these back in the same transaction.
  - **demand_quote_revisions:** sets v_* = next_v_live, turn_exec_status, lifecycle_stage (from `next_lifecycle_stage`), turn_seq += 1, committed_wal_lsn, updated_at_utc.
  - **demand_quote_worm_ledger:** one row per commit with entry_kind = p18. The code reads `trim(row_chain_sha256)` from the newest row by ledger_seq; a committed receipt with no row fails validation. The chain formula is `sha256(prev || ':' || payload_sha || ':' || sig)`, mirrored at frozen_snapshot_signing.py:58 (`060.sql:834-842`). I added nullable columns for the function to fill: turn_seq, prev_row_chain_sha256, turn_payload_sha256, proposer_auth_mode, notary_key_id, notary_ed25519_sig_hex.
  - **demand_quote_turn_events:** one row per turn holding inline_glassbox_json, overflow_claim_blob_uri and overflow_claim_sha256. Load reads the newest row by turn_seq. Nullable extras for the other parameters: turn_exec_status, prose_gate_status, is_frozen_issuance, mutated_spec_group_ids, sub_aggregate_digest_sha256, saga_generation, idempotency_key, event_archive_*, last_processed_signal_seq.
  - **demand_frozen_quote_snapshots (frozen only):** exactly one row per (tenant, case, revision); a UNIQUE constraint enforces this.
    - From the 10-tuple jsonb keys: kernel_git_sha, cartridge_merkle_root, demand_evidence_merkle_root, lifted_symbolic_envelope_merkle_root, calibration_map_sha256, compliance_and_scope_envelope_sha256, authority_grant_chain_sha256, reproducibility_vector_sha256, snapshot_sha256, pinned_activation_seq, validity_expires_at_utc, lifted_envelope_claim_blob_uri.
    - From the parameters or computed: v_live_sealed = next_v_live, turn_seq, notary_key_id, notary_ed25519_sig_hex, prev_worm_chain_sha256, worm_chain_sha256, committed_wal_lsn.
    - Not in the payload, and NOT NULL here: `kleppmann_fencing_token` (bigint). G must pick a source; my guess is preemption_epoch or the job lease_token. `notary_key_role_scope` is nullable (the reader falls back to `notary_public_keys.key_role_scope`).
  - **demand_transactional_outbox (when p24 is not NULL):** event_type, payload_json (stripped), event_idempotency_key, which is NOT NULL and read with `str()`, so G must derive one when p26 is NULL. Frozen issuance fails if no row exists for its event_type.
- **Separate function `public.commit_verified_quote_turn(...)`** (rfq_turn_persistence_adapter.py:97, transactional_quote_repo.py:226): 12 parameters (tenant, quote_case_id text, revision, lifecycle_stage, expected_v_proposal int, v integer[7], pinned_cartridge_sha256, snapshot_sha256, notary_grant_id, sig_hex, state_summary jsonb, claim_check_blob_uri). It upserts `demand_technical_quote_turns`, whose PK is (tenant_id, quote_case_id, revision_label), and returns pg_lsn (cast to `::text`).
  - `quote_case_id` is TEXT: it holds the external_case_ref or the uuid as text.
  - I wrote CHECK `chk_dtqt_claim_check_blob_uri_canonical` from the 058:127/064 contract: container demand-rfq-sanitized, path segment 4 = tenant_id, no `..`.
- Also from G: `count_runnable_demand_rfq_work_items()`; the RLS policy `rls_demand_technical_quote_turns`; RLS on `demand_installed_base_assets`, which also uses the GUC `app.current_buyer_account_id`; and `demand_quote_cases` being reachable from `pg_supply_governance_and_brake_repository`.

#### Low-confidence choices
- **Code bug, so no CHECK on turn_exec_status:** intake (adapter.py:4259) inserts `turn_exec_status='QUEUED_PENDING_TURN'`, which is not in `TurnExecutionStatus`. `TurnExecutionStatus(str(...))` will raise when that row is loaded.
- **CHECKs I added** (closed sets in code, or migration-named):
  - pin_lifecycle_state (036 mirror)
  - PO verdict, all 7 values including the 074 value, so 074 is a no-op
  - rfq_jobs job_kind, execution_mode and status
  - outbox status
  - eval_split_partition
- **Defaults I guessed:**
  - rfq_jobs.job_priority_band = 2 (neutral; the intake insert omits it)
  - outbox.max_attempts = 10
  - quote_cases.case_status = 'ACTIVE_OPEN' (the repository insert omits it)
- **Type choices:**
  - v_* are integer, to match the function's integer[].
  - turn_seq and ledger, signal and progress sequences are bigint identity columns.
  - committed_wal_lsn is pg_lsn.
  - sha columns are text even though the code calls `trim()`, which suggests the originals were CHAR(64).
- **Surrogate PKs I invented** (the code never reads them): turn_event_id, fingerprint_id, anchor_id (read but never bound), tombstone_id, cache_entry_id, audit_event_id, clause_id (demand_deontic_clauses).
- **Tables nothing in the code writes:** demand_rfi_packets, demand_buyer_rfi_items, demand_deontic_clauses, demand_page_extraction_cache, demand_installed_base_assets. I built them from their reads only, so their writers' columns are unknown.
- **Kept permissive:**
  - No FKs: no code relies on cascades or on catching FK violations.
  - `demand_case_artifacts.artifact_role` and `airlock_disposition` are nullable; intake passes NULL roles.
  - `demand_quote_cases.external_case_ref` is indexed but not unique.
- **WORM triggers:** I added UPDATE/DELETE rejection (SQLSTATE 55000) on worm_ledger, frozen_quote_snapshots and job_progress_events, using a local trigger function `trg_demand_quote_core_reject_worm_mutation()`. G may prefer the shared `trg_forbid_worm_mutation()`.


## Quotation governance and FinOps (migration 006)

### E_demand_governance_finops notes

All 15 assigned names are real objects: 14 tables plus one view (`v_demand_live_model_slot_bindings`). None are query-local names.

#### Validator
`compiled OK: 40 | failed: 1`. The one failure is a PREPARE artifact, not a schema error:
`pg_platform_ops_and_daemon_repository.py:997` runs `shadow_canary_monthly_cap_micro_inr = LEAST(%s, %s)`. With both parameters untyped, PREPARE resolves them as text. At runtime psycopg3 binds Python ints as int2/int4/int8/numeric, so `LEAST` gives an integer and the assignment to bigint works.

#### Seed rows
- `finops_rate_cards`: 9 rows, exactly `CANONICAL_DAY1_RATE_CARDS` (pg_finops_ledger_adapter.py:32-123), inserted with ON CONFLICT DO NOTHING. Every rate_card_id that foundry_model_router_adapter.py's canonical bindings use is in this set. `GPT5_MINI_PLACEHOLDER_RATE_CARD_ID` is the gpt-4.1 card. The code falls back to these values when a row is missing, so the seed matches that behaviour.
- `supply_model_slot_bindings` gets no seed. When it is empty, the router falls back to `build_canonical_india_slot_bindings()`, but the control-room view then shows no slots.

#### Low-confidence choices
- View filter: `is_active AND plane_quota_pool = 'DEMAND_LIVE_75PCT_POOL'`. I inferred this from the name ("demand_live" matches the enum value). The original came from 027:48-95 or 060. The view uses `security_invoker = true` so RLS on the base table applies.
- sha256 and hex columns are `text`. Every read goes through `trim()`, so the originals were probably `CHAR(64)`/`CHAR(32)`, but no code text says so. The same applies to w3c_trace_id and span_id, and to idempotency_key in demand_rendered_proposals.
- WORM triggers (`BEFORE UPDATE OR DELETE`, raising an error) on: finops_usage_ledger, demand_kill_switch_audit_events, demand_uat_evaluation_runs, demand_isotonic_calibration_maps, demand_uat_safety_exception_overlays, demand_portal_turnaround_fills. Docstrings call these tables WORM/append-only, and no code UPDATEs or DELETEs them. They use an area-local trigger function `public.trg_e_area_forbid_worm_mutation()`. The contracts list a shared `public.trg_forbid_worm_mutation()` (G area); G may want to repoint the triggers to it. If tenant purge or test teardown DELETEs rows, these triggers will block it (TRUNCATE is not affected).
- `UNIQUE (tenant_id, request_id)` on demand_uat_evaluation_runs, from the code comment "One scorecard per request". No code catches a violation.
- Partial unique index `(tenant_id, supersedes_overlay_id) WHERE supersedes_overlay_id IS NOT NULL`. The overlay repo maps 23505 to `DUPLICATE_SUPERSEDES_ACTIVE_TIP_CONFLICT`. The original may also have stopped two RATIFIED_ACTIVE roots for one (case_id, item_tag_or_slot_key); I left that out.
- `audit_seq` is `bigint GENERATED BY DEFAULT AS IDENTITY` because the code reads it back from RETURNING.
- `tpm_quota_limit` is bigint (my choice); all other counts and bps values are integer.
- `finops_rate_cards` may originally have had `calibration_source` and timestamp columns (the "060 SQL publisher" takes `calibration_source`). No SQL in the code reads them, so I left them out.
- CHECK constraints are added only for closed Python enums: tiers, stages, action kinds, kill-switch auth modes, lease status, economic plane, cohort, cache disposition, provider, plane pool, UAT scope and status, exception class, adjudication status, envelope mode, format kind, and proposal status (PENDING_COUNTERSIGN/RATIFIED/REJECTED/EXPIRED). The constraint names are mine; 072-074 do not reference these tables.

#### Candidate FKs not added (the code does not rely on them)
- `demand_finops_envelopes.worm_event_id -> supply_governance_worm_ledger(event_id)` (F area). The code checks that the row exists and sets the value to NULL before upserting (control-room repo :754-766), which strongly suggests the original had an FK. Add it if F makes `event_id` unique.
- demand_uat_evaluation_runs.request_id -> demand_uat_evaluation_requests; demand_portal_turnaround_fills.render_id -> demand_rendered_proposals; demand_finops_tranche_leases.settled_usage_event_id -> finops_usage_ledger; finops_usage_ledger.rate_card_id -> finops_rate_cards. The last one would reject rate cards that exist only in the code fallback.

#### Expected from other areas
- RLS policies and FORCE RLS on all tenant tables (not on finops_rate_cards, which is read without a tenant). Roles `quotation_app_runtime` and `quotation_canary_verifier`: SUPPLY_CHIRAL_CANARY_WRITE_TABLES gives the canary role writes on demand_uat_evaluation_requests and demand_uat_evaluation_runs.
- `notary_public_keys`, `supply_governance_worm_ledger`, `demand_rfq_jobs` and `demand_quote_cases` are used next to my tables but belong to other areas.


## Platform, security, tenancy (migration 007)

### F_platform_security_tenancy: notes

**Not created (on purpose):** `schema_migrations` (migrate.py:36 creates it). `_qss35_hnsw_smoke` is a `CREATE TEMP TABLE ... ON COMMIT DROP` pgvector smoke probe (migrate.py:386). `local_dead_letters` and `synced_file_watermarks` are **SQLite** tables of the on-prem sync client (platform_sync.py:484/498; `?` params, `INSERT OR REPLACE`), so they don't belong in Postgres. Those three account for the 8 statements that the validator reports as "syntax error" or "schema_migrations missing".

**Sign-in / tenant lookup (most important)**
- The resolver (postgres_entra_tid_resolver.py:53) runs `SELECT tenant_id FROM public.tenants WHERE primary_entra_tid = $tid AND is_active` inside `role_scoped_read_tx`. That transaction sets no `app.current_tenant_id`. So G must **not** put a tenant-GUC RLS policy on `tenants` that hides rows from `quotation_app_runtime` here, or every lookup returns NULL.
- Sign-in needs one row per tenant: `tenants(tenant_id, tenant_slug UNIQUE, display_name, is_active=true, primary_entra_tid=<Entra tid>)`. Rows are written only by `SELECT public.onboard_tenant_record(tenant_id, slug, display_name, primary_entra_tid)` (pg_tenant_governance_repository.py:986/1968). That is a G-area function I have not defined, and it must INSERT into `tenants`.
- The code does **not** require a tenants row for the local dev tid `00000000-0000-4000-8000-000000000001` (EPHEMERAL_OIDC_TENANT_TID). `resolve_tenant_id_from_claims_async` (auth_entra_oidc.py:144) tries these in order:
  1. the JWT `tenant_id`/`app_tenant_id` claim;
  2. the resolver;
  3. `explicit_tenant_id`, only when tid == the ephemeral tid;
  4. otherwise `uuid5(NAMESPACE_URL, "entra-tenant:<tid>")`.

  Without a row, local sign-in still succeeds with the derived id. But tenant-profile and onboarding screens (`get_tenant_profile` → NULL), worker tenant scans (`WHERE is_active` in pg_fenced_job_queue_adapter.py:117, postgres_demand_job_queue_adapter.py:1089, canary_eval_worker.py:894) and the job queue will not see that tenant. For a working local system, seed one `tenants` row with `primary_entra_tid = 00000000-0000-4000-8000-000000000001` and the tenant_id the ephemeral tokens resolve to.
- Writes on every sign-in (`sync_principal_audit_mirror`, pg_principal_and_posture_adapter.py:79):
  - reads `tenant_principal_revocation_fences` and `tenant_user_role_bindings`;
  - upserts `users`;
  - deletes and upserts `user_role_grants` (`granted_source='ENTRA_APP_ROLE_JWT'`).

  The JWT verifier also reads fences and bindings (`resolve_principal_roles_and_cutoff_ro_async`) and `auth_revoked_jwt_tokens`. All of these need only the tables, with no seed rows. Because of that uuid5 fallback I deliberately added **no FK** from tenant_id to `tenants`.

**WORM**
- `supply_governance_worm_ledger`: the only INSERT is pg_worm_notary_adapter.py:392. Every other file (precedent_canary, cohort_barrier, control_room, trace_recorder, demand_intake) only reads it.
  - Added BEFORE UPDATE/DELETE and BEFORE TRUNCATE triggers that call `public.trg_forbid_worm_mutation()`.
  - Added `UNIQUE (tenant_id, prev_chain_sha256)` (the DuplicateWormPrevChainForkError contract) plus the CHECKs on event_type (22 values) and auth_mode (4 values).
  - `seq_id` is an IDENTITY column, so its sequence is named `supply_governance_worm_ledger_seq_id_seq`, as the G-area REVOKE contract expects.
- `notary_public_keys`: 11 files register keys with `INSERT ... ON CONFLICT (key_id) DO NOTHING`; four of those inserts omit `key_role_scope`, so it defaults to WORKBENCH_GOVERNANCE. The one updater (tenant_governance:2307) changes only is_active, retired_at_utc and compromised_revoked_at_utc.
  - `trg_guard_notary_public_key_immutability()` allows exactly that. It rejects changes to key id, tenant, algorithm, public key, scope or activation time, any un-retire or un-compromise, and any DELETE. TRUNCATE is also blocked (contract SUPPLY_PRE_054_WORM_TRUNCATE_TABLES).
  - Smoke test: every real write pattern passes and the forbidden mutations raise.
- `demand_read_audit_events` is append-only (trigger added). Its action_code CHECK includes all 12 codes from `_ALLOWED_READ_AUDIT_ACTIONS`. migrations/072 finds the CHECK by its definition, and I ran it against this schema: it is a no-op and does not raise.
- I define both trigger functions with CREATE OR REPLACE. If G also defines `trg_forbid_worm_mutation()`, keep one definition with identical semantics.

**Owned by others / not expressible here**
- `public.current_bound_tenant_uuid()` (epoch_release:1542), `public.supply_post_dml_wal_lsn()`, `public.onboard_tenant_record(...)`, `public.register_calibrated_finops_rate_card(...)`, RLS policies (names in supply_sql_closure_contracts.py:322) and roles all belong to G.
- `workflow_mutation_diffs` and `workflow_trace_worm_links` have **no Python writer**. In the lost 066.sql they were filled by capture triggers that read the `app.current_trace_id`, `app.current_span_id` and `app.current_trace_detail_level` GUCs set in pg_pool.py:150. I created only the tables, so trace X-Ray shows 0 diffs and 0 WORM links until those triggers exist.
- The trace recorder docstring says "Partitioned" journal. I used plain tables with PK `(tenant_id, w3c_trace_id, w3c_span_id)` so the spans insert's `ON CONFLICT DO NOTHING` has a target.

**Low-confidence choices**
- **Hash columns:** they are `text`, not CHAR(64), even though the code `trim()`s them, which hints CHAR(64) in the originals. `output_si_exponents` is `smallint[]`.
- **CHECK constraints:** I added them only for code enums: SystemRole on role columns, proposal and binding status, daemon status, sync_mode (it includes the legacy `DEMAND_INTAKE`), wip_mode, dead-letter status, trace level, ring_layer, span status, root cause and eval corpus. I skipped `preset_code`, `envelope_kind`, `request_status`, `granted_source` and `seniority_tier` because their value sets are open or contain legacy values.
- **`chk_finops_envelope_sig_not_doubled_sha256`:** the name comes from the contract. The predicate (first 64 hex ≠ last 64 hex) is my reconstruction.
- **`tenants.primary_entra_tid`:** non-unique partial index. A unique one (one active tenant per Entra tid) is arguably intended, but the resolver tolerates duplicates with LIMIT 1.
- **No FKs anywhere:** joins only, and no handling of cascades or FK errors in this area. Candidates if wanted: reference_slices.skill_id → playbooks, and daemon_id → platform_sync_daemons.

**Validator caveat:** the shared validate.py cascades after the first failure. Its `DEALLOCATE ALL` drops psycopg's own auto-prepared statements, which then shows up as "prepared statement _v already exists" on every following statement. With `prepare_threshold=None` on the connection (my patched copy at scratchpad/F_tmp/validate_F.py), the result is **159 OK, 9 failed**: all 9 are the SQLite, schema_migrations and current_bound_tenant_uuid cases above.


## Extensions, roles, sequences, functions, grants, row-level security (migration 001, 009)

### G_security_and_functions: notes

Load it after the area A–F files. It is idempotent: loaded twice on top of A–F it ran cleanly both times. `SELECT public.g_reapply_security_posture();` re-applies the grants and RLS after any table is added.

#### Testing
I tested in g_scratch (since dropped), with A–F loaded and then G, running as `quotation_app_runtime` with the tenant GUC set:
- Turn commits: commit, IDEMPOTENT_REPLAY, OCC conflict, frozen issuance, REVISION_ALREADY_FROZEN, and both rfq upsert paths.
- Regime-6: the pooled path and the hydrator path both attach, and FTS works through the parent.
- KEDA counters, purge and posture probe. The probe reports runtime not superuser, NOBYPASSRLS, and 0 unforced tables.
- RLS: `tenants` is readable without the GUC, tenant tables are hidden, and another tenant sees nothing.

Result of `validate.py ALL`: 944 OK, 12 failed, none of them involving G (platform_sync, ready_base CTE, schema_migrations, an E type issue).

#### Functions: what each one reads and writes
- **current_bound_tenant_uuid()**: reads the GUC `app.current_tenant_id`; returns NULL when it is unset or invalid. **supply_post_dml_wal_lsn()**: WAL LSN as text. **supply_is_strictly_increasing_smallint_array(smallint[])**: for A's possible CHECK. **g_assert_bound_tenant(uuid)**: raises 42501 when the argument does not match the GUC.
- **commit_verified_copilot_turn** (SECURITY DEFINER, 29 parameters as in D's notes; returns `committed, conflict_code, committed_turn_seq bigint, committed_wal_lsn pg_lsn`):
  - Reads:
    - demand_quote_revisions, locked FOR UPDATE (lifecycle_stage, turn_exec_status, turn_seq, preemption_epoch, committed_wal_lsn, v_intake..v_proposal)
    - demand_quote_turn_events.idempotency_key
    - demand_quote_worm_ledger (row_chain_sha256 by ledger_seq)
    - when frozen: notary_public_keys (key_id, tenant_id, key_role_scope, compromised_revoked_at_utc)
  - Writes:
    - UPDATE revisions: v_* (7), turn_seq, turn_exec_status, lifecycle_stage, preemption_epoch, committed_wal_lsn, updated_at_utc.
    - INSERT worm_ledger: tenant_id, quote_case_uuid, revision_label, entry_kind, turn_seq, prev_row_chain_sha256, turn_payload_sha256, row_chain_sha256, proposer_auth_mode, notary_key_id, notary_ed25519_sig_hex.
    - INSERT turn_events: tenant_id, case, revision, turn_seq, turn_exec_status, prose_gate_status, is_frozen_issuance, mutated_spec_group_ids, inline_glassbox_json, overflow_claim_blob_uri, overflow_claim_sha256, sub_aggregate_digest_sha256, saga_generation, idempotency_key, event_archive_blob_uri, event_archive_sha256, last_processed_signal_seq.
    - When frozen, INSERT frozen_quote_snapshots: every column D lists. `kleppmann_fencing_token = expected_turn_seq + 1`, per frozen_snapshot_signing.py ("060:935 v_next_turn"). `notary_key_role_scope` comes from notary_public_keys.
    - When an event type is given, INSERT demand_transactional_outbox: event_id, tenant, case, revision, event_type, event_idempotency_key, payload_json (with `cognitive_frame_pin` and `next_lifecycle_stage` removed), w3c_traceparent (built from the GUCs `app.current_trace_id` and `app.current_span_id`), status, lease_token, attempt_count.
- **commit_verified_quote_turn**(uuid, text, text, text, bigint, integer[], text×4, jsonb, text) → pg_lsn, SECURITY DEFINER. Reads and upserts demand_technical_quote_turns (all of its columns). It does an UPDATE then an INSERT, with no ON CONFLICT. OCC on the stored v_proposal raises 40001.
- **onboard_tenant_record**(uuid, text, text, uuid), SECURITY DEFINER. Reads and inserts `tenants` (tenant_id, tenant_slug, display_name, is_active, primary_entra_tid, created_at_utc). Idempotent per tenant_id; a slug already taken raises 23505.
- **register_calibrated_finops_rate_card**(text×3, bigint×5), SECURITY DEFINER. Upserts finops_rate_cards (its 8 columns) with ON CONFLICT (rate_card_id).
- **purge_expired_auth_revoked_jwt_tokens_bounded**(timestamptz, bigint) → bigint, SECURITY DEFINER. Deletes from auth_revoked_jwt_tokens by expires_at_utc, across all tenants.
- **count_runnable_ingestion_work_items / _compiler_outbox_events / _demand_rfq_work_items** → bigint, SECURITY DEFINER. They return 0 when the table is missing. Columns read:
  - platform_fenced_jobs: status, attempt_count, max_attempts, lease_expires_at
  - supply_transactional_outbox: event_type, status, attempt_count (< 5), lease_expires_at
  - demand_rfq_jobs: status, execution_mode, attempt_count, max_attempts, lease_expires_at, updated_at
- **probe_pg_audit_posture_ro()**, SECURITY DEFINER: reads pg_roles, pg_extension, settings and pg_class.
- **Regime-6** (children `<parent>_p_<sha[:24]>`, created `LIKE parent INCLUDING ALL`, with forced tenant RLS and a validated sha CHECK before ATTACH):
  - `stage_detached_regime6_epoch_tables(char64)`, `finalize_detached_regime6_epoch_tables(char64)`, `attach_regime6_epoch_partition(char64)` → text LSN.
  - `prepare_sealed_regime6_staging_for_tenant(uuid, char64)` and `finalize_and_attach_sealed_regime6_for_tenant(uuid, char64)` → text, both SECURITY DEFINER.
  - `ensure_regime6_epoch_partition_for_sealed_epoch` always raises, because it is retired.
  - Tables touched: cartridge_retrieval_chunks and cartridge_lexical_synonyms (parents) and their children. A parent that is not partitioned is handled by INSERT…SELECT from the staging table.
- **Triggers for C:**
  - `trg_guard_supply_cartridge_epochs_immutability`: only `active_flag` and `revocation_mode` may change; DELETE is rejected.
  - `trg_forbid_sealed_template_pack_mutation`: rows with a non-NULL cartridge_epoch_sha are frozen.
  - BEFORE TRUNCATE triggers using F's `trg_forbid_worm_mutation()` on the 16 pre-054 WORM tables that lack one.

#### Grants and RLS
- Roles quotation_app_runtime, quotation_canary_verifier and quotation_keda_counter_owner: NOLOGIN NOBYPASSRLS.
- **Runtime and canary both get SELECT/INSERT/UPDATE/DELETE on every table.** The strict "chiral" canary split (SELECT on 49 tables plus writes on 6) is NOT reproduced. The canary pools in bootstrap/canary_jobs.py drive the compiler, epoch and safety repositories, which write many more tables.
- On the WORM tables, DELETE is revoked everywhere. UPDATE is revoked where no code UPDATE or upsert exists (lists are in the function). The 3 overlay views are read-only, and every public view is set to `security_invoker`.
- **RLS:** every table with a `tenant_id` gets `tenant_id = current_bound_tenant_uuid()`, plus NULL rows when the column is nullable, with FORCE.
  - Excluded: `tenants` and `schema_migrations`. The only reads that run without a GUC are the tenants/entra lookups, finops_rate_cards (which has no tenant_id) and the SECURITY DEFINER functions.
  - The 10 policy names come from the contract.
  - Additional RESTRICTIVE SELECT policies apply to `app.current_buyer_account_id` (demand_installed_base_assets) and `app.current_partner_profile_id` (partner_scoped_lexical_aliases).

#### Uncertainties
- **commit_verified_copilot_turn semantics are reconstructed. These checks are guesses:**
  - stage must be in the 10-value set
  - S8 is allowed only when frozen
  - a non-frozen turn on a frozen revision returns REVISION_ALREADY_FROZEN, except for `POST_COMMIT_REVOKE_NOTICE`
  - no slot may decrease
  - `IN_FLIGHT_PREEMPTION_COMMIT` bumps preemption_epoch (no other SQL ever bumps it)
  - STALE_SCREEN applies when `client_view_lsn` < the revision's committed LSN
  - replay is detected by turn_events.idempotency_key
  - The Ed25519 signature is not verified in SQL.
- **Router bug:** quotation_rfq_router.py:1485 does `OccConflictCode(receipt.conflict_code)`, and 'IDEMPOTENT_REPLAY' is not a member of that enum. So a replayed turn probably returns a 500 there. This comes from the adapter contract, not from my choice.
- **Not written:** turn_events.sanitized_projection_* (no writer is known), and the 066 trace capture triggers for workflow_mutation_diffs and workflow_trace_worm_links (which tables they cover and how they redact is unknown).
- **`acquire_supply_page_lexorank_split_lock` is not created**, because nothing calls it.
- **pgaudit is not installed locally,** so the posture probe reports `passed=false` for that reason alone.

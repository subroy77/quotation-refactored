# Business modules

The code is arranged by technical layer (`core/`, `adapters/`, `bootstrap/`), so one business module is spread across
several folders. This page names the modules and says where each one lives, what runs it, which API routes and
screens belong to it, and which database tables it writes.

- **Source of truth:** `docs/module_map.toml` lists, for each module, the folders and files it owns, in `src/` and `web/src/`.
- **Kept current by a test:** `tests/fitness/test_module_map.py` fails when a file belongs to no module, or when an entry points at a file
  that no longer exists. When you add a file, add it (or its folder) to the map.
- **Ownership is by folder,** following where the code already sits. Modules still import each other; the "depends on" lines show where.
- **A table belongs to the module whose code writes it most.** That is a measurement, not a design decision, so a few placements
  are surprising (the operations screens in `platform` write FinOps envelopes, for example).

Facts below (sizes, routes, tables) were measured on 2026-12-19 and will drift; the map file and its test will not.

## How the modules fit together

```
 catalogue PDFs                                                  customer enquiries
      │                                                                  │
      ▼                                                                  ▼
 catalog_ingestion ─► catalog_guild ─► catalog_compiler            enquiry_intake
                                          │    ▲                          │
                               safety_engineering                         ▼
                                          │                     quotation_copilot ◄── reads the cartridge
                                          ▼                               │
                                   catalog_studio                         ▼
                                          │                      proposal_issuance ─► offer documents
                                          ▼                               │
                                    epoch_release ─► cartridge ───────────┘
                                                                quotation_governance (quality, control room)

 tenant_governance (policies, FinOps)   platform (sign-in, database, queue, storage, ops)   shared_kernel (shared types)
```

The catalogue side must produce a sealed epoch before quoting can use it. That is also the order to test them in (see the end of this page).

## Summary

| Module | Runs in | Backend files / lines | API operations | Frontend files | Tables written |
|---|---|---|---|---|---|
| Catalog ingestion (`catalog_ingestion`) | ingestion worker, gateway | 41 / 29,167 | 38 | 10 | 16 |
| Catalog guild extraction (`catalog_guild`) | compiler worker, gateway | 13 / 8,424 | 13 | 0 | 9 |
| Catalog compiler (`catalog_compiler`) | compiler worker, gateway | 23 / 19,457 | 39 | 15 | 7 |
| Safety engineering (`safety_engineering`) | compiler worker, gateway | 20 / 17,679 | 5 | 3 | 24 |
| Catalog studio (`catalog_studio`) | gateway | 16 / 10,279 | 29 | 11 | 15 |
| Epoch release and cartridge (`epoch_release`) | compiler worker, gateway, canary worker | 26 / 18,030 | 0 | 2 | 24 |
| Enquiry intake (`enquiry_intake`) | quotation worker | 32 / 22,937 | 0 | 3 | 16 |
| Quotation copilot (`quotation_copilot`) | quotation worker, gateway | 53 / 29,003 | 47 | 12 | 13 |
| Proposal and issuance (`proposal_issuance`) | quotation worker | 22 / 11,624 | 0 | 2 | 4 |
| Quotation governance (`quotation_governance`) | canary worker, gateway | 12 / 5,893 | 14 | 9 | 5 |
| Tenant governance and FinOps (`tenant_governance`) | gateway | 13 / 10,879 | 16 | 3 | 14 |
| Platform (`platform`) | gateway, migrate job | 44 / 25,839 | 49 | 23 | 26 |
| Shared kernel (`shared_kernel`) | library | 76 / 49,444 | 0 | 0 | 0 |

API operations count the routes defined in the module's own router files. Routes for intake and issuance are in the quotation router, so they count under `quotation_copilot`.

## Catalog ingestion (`catalog_ingestion`)

Takes in the supplier catalogues (PDFs): upload, discovery of new sources, triage of what each document is, and optical extraction of pages, tables and text with coordinates. PDFs are parsed in a sandboxed subprocess.

- **Runs in:** Ingestion worker (`catalog_ingestion_worker`), plus upload and triage routes in the gateway.
- **API:** `/api/v1/supply/artifacts` (5), `/api/v1/supply/batches` (7), `/api/v1/supply/cache` (1), `/api/v1/supply/cohort` (2), `/api/v1/supply/corpus-triage` (4), `/api/v1/supply/daemon-ingest` (3), `/api/v1/supply/discovery` (5), `/api/v1/supply/extract-optical` (1), `/api/v1/supply/jobs` (1), `/api/v1/supply/outbox` (1), `/api/v1/supply/triage` (2), `/api/v1/supply/triage-queue` (2), `/api/v1/supply/uploads` (4).
- **Frontend (10 files):** `AdaptiveBatchPoller.tsx`, `CatalogReTriageControlsPanel.tsx`, `GlobalActivityPill.tsx`, `Screen5ADiscoveryTray.tsx`, `Screen5ASourceDropDrawer.tsx`, `Screen5ATriageStudio.tsx`, `SliceRowEditor.tsx`, `TriageReasoningSuperscript.tsx`, `supplyFolderPreflight.ts`, `workers`.
- **Writes (16 tables):** `supply_advisory_audit_events`, `supply_artifact_unit_refs`, `supply_batch_manifest_pins`, `supply_connector_sync_cursors`, `supply_coordinate_anchors`, `supply_discovered_external_candidates`, `supply_family_revision_heads`, `supply_ingestion_jobs`, `supply_page_extraction_cache`, `supply_source_artifacts`, `supply_source_slices`, `supply_steward_triage_pins`, `supply_triage_reanalysis_candidates`, `supply_triage_reanalysis_runs`, `supply_upload_batches`, `supply_upload_sessions`.
- **Depends on (import count):** `catalog_compiler` (5), `tenant_governance` (3), `proposal_issuance` (3), `epoch_release` (2), `safety_engineering` (1), `enquiry_intake` (1), `catalog_studio` (1), `catalog_guild` (1).
- **Size:** 41 files, 29,167 lines. Folders and files: see `[catalog_ingestion]` in `docs/module_map.toml`.

## Catalog guild extraction (`catalog_guild`)

Uses AI specialists (the "guild") to read extracted catalogue slices and propose structured product facts: fabrication formulas, constraint graphs, safety envelopes. Runs are checkpointed so they can resume.

- **Runs in:** The compiler worker, as part of compilation; gateway routes for guild runs.
- **API:** `/api/v1/supply/guild` (13).
- **Writes (9 tables):** `supply_compiled_cad_fabrication_asts`, `supply_compiled_family_constraint_drgs`, `supply_cross_slice_dependency_edges`, `supply_family_safety_envelope_approvals`, `supply_glass_pad_module_catalog`, `supply_invited_custom_features`, `supply_join_revocation_log`, `supply_slice_guild_runs`, `supply_slice_guild_step_checkpoints`.
- **Depends on (import count):** `catalog_compiler` (13), `safety_engineering` (9), `catalog_ingestion` (5), `quotation_copilot` (3), `catalog_studio` (1), `epoch_release` (1).
- **Size:** 13 files, 8,424 lines. Folders and files: see `[catalog_guild]` in `docs/module_map.toml`.

## Catalog compiler (`catalog_compiler`)

Turns extracted slices into the product model: families, ordering-code grammars (morphology), OEM matrices and the rule graph. Reconciles conflicts between sources.

- **Runs in:** Compiler worker (`catalog_compiler_worker`), plus compiler routes in the gateway.
- **API:** `/api/v1/supply/compiler` (39).
- **Frontend (15 files):** `CompilerDiagnosticsInboxPanel.tsx`, `CrossSliceJoinLifecyclePanel.tsx`, `DialectAndGapInboxPanel.tsx`, `FamilyOntologyExplorerPanel.tsx`, `MorphologyAndCouplingGraph.tsx`, `Screen5SupplyStudio`, `Stage2CompilerEngineBar.tsx`, `SupplyCausalProofDagPanel.tsx`, `generated`, `studioApi.ts`.
- **Writes (7 tables):** `supply_compiled_oem_barrier_couplings`, `supply_compiled_oem_matrices`, `supply_consumer_inbox`, `supply_dirty_family_lowering_queue`, `supply_extracted_slice_irs`, `supply_reconciliation_conflict_tickets`, `supply_transactional_outbox`.
- **Depends on (import count):** `catalog_ingestion` (25), `safety_engineering` (14), `catalog_guild` (5), `catalog_studio` (3), `proposal_issuance` (3), `epoch_release` (2), `quotation_copilot` (2).
- **Size:** 23 files, 19,457 lines. Folders and files: see `[catalog_compiler]` in `docs/module_map.toml`.

## Safety engineering (`safety_engineering`)

Checks that products are physically and legally safe to offer: pressure-temperature envelopes, corrosion, clearances, statutory certificates. Holds the normative packs (standards tables such as flange drillings, pipe schedules) and the tenant's binding to an industry pack.

- **Runs in:** The compiler worker, as part of compilation; gateway routes for the normative pack studio.
- **API:** `/api/v1/supply/compiler/safety/normative-packs` (5).
- **Frontend (3 files):** `CadSimulatorSubPanel.tsx`, `NormativeStandardsAuthoringDrawer.tsx`, `SafetyAndStandardsPanel.tsx`.
- **Writes (24 tables):** `supply_brochure_fluid_ir_claims`, `supply_chemical_species`, `supply_compiled_clearance_asts`, `supply_compiled_corrosion_asts`, `supply_compiled_pt_envelope_asts`, `supply_compiled_statutory_asts`, `supply_family_insertion_envelopes`, `supply_family_wetted_role_maps`, `supply_guarded_material_upgrade_edges`, `supply_normative_corrosion_sources`, `supply_normative_flange_drillings`, `supply_normative_isocorrosion_bands`, `supply_normative_pack_drafts`, `supply_normative_pack_releases`, `supply_normative_pipe_schedules`, `supply_normative_pt_curves`, `supply_normative_thread_specs`, `supply_physics_ir_edges`, `supply_physics_ir_nodes`, `supply_statutory_cert_artifacts`, `supply_statutory_grant_hyperedges`, `supply_statutory_kg_edges`, `supply_statutory_kg_nodes`, `tenant_vertical_pack_bindings`.
- **Depends on (import count):** `catalog_compiler` (12), `quotation_copilot` (5), `epoch_release` (4), `catalog_ingestion` (3), `catalog_studio` (2), `catalog_guild` (2).
- **Size:** 20 files, 17,679 lines. Folders and files: see `[safety_engineering]` in `docs/module_map.toml`.

## Catalog studio (`catalog_studio`)

Where catalogue stewards curate the compiled catalogue: overlays and pins, rule authoring, preferences, feedback notes, the reference desk, and proposal templates (stationery). Safety-relevant changes need a second key from a safety approver.

- **Runs in:** Gateway routes.
- **API:** `/api/v1/supply/feedback-notes` (1), `/api/v1/supply/governance/proposals` (4), `/api/v1/supply/reference-desk` (3), `/api/v1/supply/reference-pack` (2), `/api/v1/supply/studio` (12), `/api/v1/supply/templates` (7).
- **Frontend (11 files):** `ConfigurationAndPhysicsWorkbench.tsx`, `PreferencesAndHooksPanel.tsx`, `RuleStudioDrawer.tsx`, `RulesFormulasSkillsDrawer.tsx`, `Screen5BStationeryStudio.tsx`, `StationeryReadinessCard.tsx`, `StudioStageStepperHeader.tsx`, `SupplyAdvisoryCopilotDrawer.tsx`, `SupplyOccRebaseBanner.tsx`, `UnifiedWhatIfSandboxDrawer.tsx`, `ZeroTabPriorityInboxPanel.tsx`.
- **Writes (15 tables):** `supply_advisory_quota_buckets`, `supply_catalog_feedback_notes`, `supply_compiler_diagnostic_proposals`, `supply_consumable_spare_kits`, `supply_epoch_promotion_seals`, `supply_feedback_fix_previews`, `supply_field_override_nominations`, `supply_legacy_replacement_mappings`, `supply_manual_and_sandbox_quote_drafts`, `supply_market_channel_lenses`, `supply_overlay_rebase_receipts`, `supply_partner_spec_profiles`, `supply_pending_lane2_epoch_proposals`, `supply_steward_curation_overlays`, `supply_steward_rule_authoring_receipts`.
- **Depends on (import count):** `catalog_compiler` (7), `catalog_ingestion` (6), `quotation_copilot` (4), `safety_engineering` (3), `epoch_release` (3), `tenant_governance` (1), `catalog_guild` (1), `proposal_issuance` (1).
- **Size:** 16 files, 10,279 lines. Folders and files: see `[catalog_studio]` in `docs/module_map.toml`.

## Epoch release and cartridge (`epoch_release`)

Seals a compiled catalogue into a versioned, signed "epoch" and builds the cartridge (bundle and retrieval index) that quoting reads. Covers canary evaluation of a candidate epoch, promotion, and rollback.

- **Runs in:** The compiler worker and the gateway; the canary worker (`canary_eval_worker`) evaluates candidate epochs.
- **Frontend (2 files):** `PreSealRecallBlastRadiusBanner.tsx`, `ReleaseAndEpochSealPanel.tsx`.
- **Writes (24 tables):** `cartridge_lexical_synonyms`, `supply_anchor_shift_rebase_receipts`, `supply_application_family_ranks`, `supply_brochure_gap_tickets`, `supply_build_family_slots`, `supply_canary_eval_requests`, `supply_canary_promotion_receipts`, `supply_compilation_builds`, `supply_compiled_drg_bundles`, `supply_compiled_family_grammars`, `supply_compiled_preference_packs`, `supply_decision_models`, `supply_decision_rules`, `supply_epoch_safety_cosigns`, `supply_eval_split_manifest`, `supply_family_dependency_edges`, `supply_family_fouling_limits`, `supply_fluid_epistemic_profiles`, `supply_material_cost_proxy_tiers`, `supply_mixture_hazard_lexemes`, `supply_precedent_mining_runs`, `supply_slot_option_preferences_and_hooks`, `supply_staged_dialect_candidates`, `supply_template_pack_bindings`.
- **Depends on (import count):** `catalog_compiler` (21), `catalog_studio` (14), `quotation_copilot` (14), `safety_engineering` (10), `quotation_governance` (4), `catalog_guild` (4), `tenant_governance` (3), `catalog_ingestion` (2), `proposal_issuance` (2).
- **Size:** 26 files, 18,030 lines. Folders and files: see `[epoch_release]` in `docs/module_map.toml`.

## Enquiry intake (`enquiry_intake`)

Takes in customer enquiries: documents, spreadsheets and drawings, mail and portal uploads. Classifies and redacts them, extracts layout and requirements with OCR and AI, and opens a quote case.

- **Runs in:** Quotation worker (`demand_rfq_worker`), plus intake routes under `/api/v1/quotes`.
- **Frontend (3 files):** `DemandProgressPoller.tsx`, `EnquiryInboxWorkspace.tsx`, `demandFolderPreflight.ts`.
- **Writes (16 tables):** `demand_authority_pins`, `demand_buyer_rfi_reply_links`, `demand_case_artifacts`, `demand_case_call_notes`, `demand_case_triage_audit_events`, `demand_chiral_column_fingerprints`, `demand_incoming_addendum_staging`, `demand_job_progress_events`, `demand_k3_gap_clusters`, `demand_ocr_subbatch_checkpoints`, `demand_po_reconciliations`, `demand_quote_cases`, `demand_quote_revisions`, `demand_rfq_jobs`, `demand_transactional_outbox`, `demand_upload_sessions`.
- **Depends on (import count):** `quotation_copilot` (35), `catalog_ingestion` (16), `epoch_release` (7), `proposal_issuance` (6), `catalog_guild` (4), `catalog_compiler` (4).
- **Size:** 32 files, 22,937 lines. Folders and files: see `[enquiry_intake]` in `docs/module_map.toml`.

## Quotation copilot (`quotation_copilot`)

Works a quote case with the engineer, turn by turn: technical configuration against the catalogue, requirement compliance, sourcing, costing, commercial terms and risk. Each turn is committed with optimistic locking and written to the audit ledger.

- **Runs in:** Turns run in the quotation worker; the gateway serves the quote screens.
- **API:** `/api/v1/quotes/cases` (37), `/api/v1/quotes/daemon-ingest/packets` (4), `/api/v1/quotes/drafts` (2), `/api/v1/quotes/manual-draft-from-reference` (1), `/api/v1/quotes/me` (1), `/api/v1/quotes/pages` (1), `/api/v1/quotes/recall-radar` (1).
- **Frontend (12 files):** `QuotationCopilotWorkspace.tsx`, `ReasoningSuperscript.tsx`, `activeQuoteContextStore.ts`, `demandGlassbox.ts`, `demandRfqApi.ts`, `generatedDemandApi.ts`, `panels`.
- **Writes (13 tables):** `demand_authority_supersession_receipts`, `demand_case_parties`, `demand_commercial_handoff_items`, `demand_compliance_verdicts`, `demand_configured_clusters`, `demand_conflict_resolutions`, `demand_engineer_assist_prompts`, `demand_enquiry_precedent_exclusions`, `demand_negative_tombstones`, `demand_signal_inbox`, `demand_spatial_anchors`, `demand_technical_assumptions`, `demand_toxic_input_anomalies`.
- **Depends on (import count):** `enquiry_intake` (20), `proposal_issuance` (12), `epoch_release` (7), `catalog_compiler` (7), `quotation_governance` (4), `catalog_ingestion` (1), `safety_engineering` (1), `tenant_governance` (1).
- **Size:** 53 files, 29,003 lines. Folders and files: see `[quotation_copilot]` in `docs/module_map.toml`.

## Proposal and issuance (`proposal_issuance`)

Produces and issues the offer: technical proposal, deviation workbook, buyer turnaround sheets, RFI packs and the PDF. Issuing freezes the revision and locks the bytes under retention.

- **Runs in:** Quotation worker (proposal outbox); routes are part of `/api/v1/quotes`.
- **Frontend (2 files):** `ProposalReleaseGateWorkspace.tsx`, `RfiAndExportReleasePanel.tsx`.
- **Writes (4 tables):** `demand_portal_turnaround_fills`, `demand_rendered_proposals`, `supply_output_template_assets`, `supply_stationery_previews`.
- **Depends on (import count):** `quotation_copilot` (20), `enquiry_intake` (7), `epoch_release` (5), `quotation_governance` (2), `catalog_compiler` (1), `catalog_ingestion` (1).
- **Size:** 22 files, 11,624 lines. Folders and files: see `[proposal_issuance]` in `docs/module_map.toml`.

## Quotation governance (`quotation_governance`)

Measures and controls quoting quality: user acceptance (UAT) runs against the dev set, confidence calibration, safety exception overlays, and the control room (kill switch, quality of service, spend per case).

- **Runs in:** The canary worker runs UAT evaluations over the dev and blind-holdout enquiries; gateway routes for the rest.
- **API:** `/api/v1/governance/demand` (6), `/api/v1/uat/calibration-maps` (2), `/api/v1/uat/dev55-overlays` (4), `/api/v1/uat/runs` (2).
- **Frontend (9 files):** `DemandAutonomyKillSwitchPanel.tsx`, `DemandControlRoomSection.tsx`, `DemandFinOpsBurnPanel.tsx`, `DemandQosAndModelSlotsPanel.tsx`, `DemandUatCrucibleSection.tsx`, `PavaCalibrationPanel.tsx`, `SupplyPavaCalibrationCard.tsx`, `UatScorecardPanel.tsx`, `demandGovernanceApi.ts`.
- **Writes (5 tables):** `demand_dev55_overlay_proposals`, `demand_isotonic_calibration_maps`, `demand_uat_evaluation_requests`, `demand_uat_evaluation_runs`, `demand_uat_safety_exception_overlays`.
- **Depends on (import count):** `quotation_copilot` (11), `epoch_release` (2), `tenant_governance` (2), `catalog_compiler` (1).
- **Size:** 12 files, 5,893 lines. Folders and files: see `[quotation_governance]` in `docs/module_map.toml`.

## Tenant governance and FinOps (`tenant_governance`)

Per-tenant policy and money: closure of the catalogue for quoting, vertical packs, governance proposals, the compilation brake, FinOps ledgers and invoice calibration, signing keys.

- **Runs in:** Gateway routes (`/api/v1/supply/closure`).
- **API:** `/api/v1/supply/closure` (15), `/api/v1/supply/vertical-packs` (1).
- **Frontend (3 files):** `ClusterDClosureAndWarmRingPanel.tsx`, `ControlPlaneSpendView.tsx`, `closureApi.ts`.
- **Writes (14 tables):** `demand_autonomy_kill_switches`, `demand_finops_tranche_leases`, `demand_kill_switch_audit_events`, `finops_usage_ledger`, `notary_public_keys`, `supply_cartridge_epochs`, `supply_compilation_brake_state`, `supply_finops_invoice_calibrations`, `supply_governance_proposals`, `supply_operator_synthesis_handoffs`, `supply_skill_playbooks`, `supply_skill_reference_slices`, `supply_tenant_band_b_policies`, `supply_verified_formula_expressions`.
- **Depends on (import count):** `epoch_release` (14), `quotation_copilot` (6), `catalog_compiler` (5), `catalog_studio` (3), `safety_engineering` (2), `quotation_governance` (1).
- **Size:** 13 files, 10,879 lines. Folders and files: see `[tenant_governance]` in `docs/module_map.toml`.

## Platform (`platform`)

Everything shared by all modules: wiring (`bootstrap/`), database pool and migrations, job queue, blob storage, sign-in and security, tracing and telemetry, operations screens, user access, sync daemons, the web app shell.

- **Runs in:** Gateway (`web_api/app.py`), migrate job.
- **API:** `/api/v1/admin/migrations` (1), `/api/v1/auth/config` (1), `/api/v1/auth/local-dev` (1), `/api/v1/auth/logout` (1), `/api/v1/auth/me` (1), `/api/v1/auth/session` (1), `/api/v1/branding/{variant}` (1), `/api/v1/finops/summary` (1), `/api/v1/governance/worm-pins` (1), `/api/v1/healthz` (1), `/api/v1/ops/diagnostics-audit` (1), `/api/v1/ops/finops` (4), `/api/v1/ops/legal-hold` (3), `/api/v1/ops/pulse-summary` (1), `/api/v1/ops/routing` (4), `/api/v1/ops/sync-daemons` (8), `/api/v1/ops/telemetry/trace-detail-level` (2), `/api/v1/ops/traces` (5), `/api/v1/ops/users` (5), `/api/v1/platform/batches` (2).
- **Frontend (23 files):** `AppleIcons.tsx`, `BpsCanvasViewport.tsx`, `GlossaryTerm.tsx`, `ScreenErrorBoundary.tsx`, `TopTelemetryBar.tsx`, `WorkbenchScreens.tsx`, `WorkflowTraceXRayDrawer.tsx`, `api.ts`, `auth`, `client.ts`, `clientUuid.ts`, `coldWakeStore.ts`, `control_plane`, `main.tsx`, `observability`, `ops`, `opsApi.ts`, `supplyPureGuards.ts`, `vite-env.d.ts`.
- **Writes (26 tables):** `auth_revoked_jwt_tokens`, `demand_case_finops_extension_requests`, `demand_case_finops_extensions`, `demand_finops_envelopes`, `demand_read_audit_events`, `platform_fenced_jobs`, `platform_job_batches`, `platform_sync_daemons`, `schema_migrations`, `supply_finops_budget_envelopes`, `supply_governance_worm_ledger`, `sync_daemon_dead_letters`, `sync_daemon_rate_buckets`, `sync_daemon_runs`, `tenant_engineer_routing_roster`, `tenant_principal_revocation_fences`, `tenant_queue_routing_policy`, `tenant_trace_runtime_controls`, `tenant_user_access_proposals`, `tenant_user_role_bindings`, `tenant_wall4_budget_partitions`, `user_role_grants`, `users`, `workflow_cognitive_witnesses`, `workflow_eval_case_captures`, `workflow_trace_spans`.
- **Depends on:** every module, because `bootstrap/` wires them all together. The rest of `platform` depends only on `shared_kernel`.
- **Size:** 44 files, 25,839 lines. Folders and files: see `[platform]` in `docs/module_map.toml`.

## Shared kernel (`shared_kernel`)

Types, enums and rules shared across modules (`src/core/shared_kernel`). The `supply/` and `demand/` subfolders hold contracts used only by the catalogue side and the quotation side.

- **Runs in:** Library only.
- **Size:** 76 files, 49,444 lines. Folders and files: see `[shared_kernel]` in `docs/module_map.toml`.

## Tables no application code writes

These tables are never written by an SQL statement in `src/`:

- **Written by database functions** in `migrations/009`: `demand_technical_quote_turns`, `demand_quote_turn_events`,
  `demand_quote_worm_ledger` and `demand_frozen_quote_snapshots` (by the quote-turn commit functions, so they belong to
  `quotation_copilot` and `proposal_issuance`); `tenants` (by `onboard_tenant_record`, `tenant_governance`);
  `finops_rate_cards` (by `register_calibrated_finops_rate_card`, and seeded by the migration).
- **Filled by bulk loads or partition management:** `cartridge_retrieval_chunks` (`epoch_release`).
- **Filled by triggers that were lost with migration 066:** `workflow_mutation_diffs`, `workflow_trace_worm_links` (`platform`).
- **Only read; nothing in this codebase fills them:** `demand_buyer_rfi_items`, `demand_rfi_packets`, `demand_deontic_clauses`,
  `demand_installed_base_assets`, `demand_page_extraction_cache`, `partner_scoped_lexical_aliases`,
  `supply_family_parametric_guards`, `supply_manual_quote_drafts`, `supply_model_slot_bindings`,
  `supply_optical_policy_profiles`, `supply_optical_lexical_rules`. The code treats them as optional: empty tables mean
  defaults. They are probably filled by tools or migrations that are not in this copy.
- **Views:** `v_demand_live_model_slot_bindings`, `v_supply_physics_steward_overlays`.

## Modules that depend on each other

31 of the 55 possible pairs import each other in both directions. The ten tightest pairs are below. They are the places to look at first if modules are ever separated
or reorganised into their own folders:

- `enquiry_intake` ⇄ `quotation_copilot` (35 and 20 imports)
- `proposal_issuance` ⇄ `quotation_copilot` (20 and 12 imports)
- `catalog_compiler` ⇄ `catalog_ingestion` (25 and 5 imports)
- `catalog_compiler` ⇄ `safety_engineering` (14 and 12 imports)
- `catalog_compiler` ⇄ `epoch_release` (2 and 21 imports)
- `epoch_release` ⇄ `quotation_copilot` (14 and 7 imports)
- `catalog_compiler` ⇄ `catalog_guild` (5 and 13 imports)
- `catalog_ingestion` ⇄ `enquiry_intake` (1 and 16 imports)
- `catalog_studio` ⇄ `epoch_release` (3 and 14 imports)
- `epoch_release` ⇄ `tenant_governance` (3 and 14 imports)

So the modules are a map of ownership, not independent units: none of them can be built or deployed without the others today.

`shared_kernel` is the largest module by lines. Much of it is contract files that record rules as data (for example
`supply_sql_closure_contracts.py`); they are shared on purpose but are worth reviewing for dead content.

## Testing one module at a time

Each step needs the output of the steps before it. Use the local stack (`docker compose up -d`) and start only the
worker the step needs, plus the gateway and the database.

| Step | Modules | Worker | Pass check |
|---|---|---|---|
| 1 | `catalog_ingestion` | ingestion worker | A few of the 105 catalogues extract to pages and slices, then all of them |
| 2 | `catalog_guild`, `catalog_compiler`, `safety_engineering` | compiler worker | Families compile with no open safety blockers |
| 3 | `catalog_studio`, `tenant_governance` | none (gateway) | Tenant bound to its normative pack; steward and safety sign-offs work |
| 4 | `epoch_release` | compiler worker, canary worker | An epoch is sealed, pinned and readable as a cartridge |
| 5 | `enquiry_intake`, `quotation_copilot` | quotation worker | One enquiry becomes a quote case and completes its turns, then the 55 dev enquiries |
| 6 | `proposal_issuance` | quotation worker | The offer documents render and the revision freezes |
| 7 | `quotation_governance` | canary worker | UAT runs score against the ground-truth offers |

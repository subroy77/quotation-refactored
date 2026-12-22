"""Ring 3A Driving Ports for Epoch Release, Precedent & Canary Gate, Catalog Studio & Tenant Governance.

Pure Python 3.12 Typing Protocols (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.epoch_release.bitemporal_epoch_switchgear import (
    QuoteCommitEpochFenceVerdict,
)
from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    PrecedentSourceRecord,
)
from src.core.contexts.catalog_stewardship.epoch_release.static_cartridge_linker import (
    StaticCartridgeLinkerReport,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
)
from src.core.contexts.catalog_stewardship.studio_curation.reference_pack_policy import (
    ClientReferencePackEnvelope,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    RuleSentencePillProjection,
)
from src.core.contexts.platform_operations.finops_budget_governor import SupplyFinOpsGateVerdict
from src.core.ports.driven.bundle_and_retrieval_ports import ArmSkuUsageHoursSample
from src.core.ports.driven.canary_and_miner_ports import (
    AnchorShiftRebaseReport,
    CanaryEvaluationReceipt,
    EmergencyHotfixForkReceipt,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    SupplyGovernanceProposalRecord,
    SupplyProposalKind,
    SupplyProposalStatus,
)
from src.core.shared_kernel.identity_and_governance import (
    ActorSignatureAttestation,
    AuthenticatedPrincipal,
    BuildSafetyMutationProfile,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    SupplyAdvisoryRequestDto,
    SupplyAdvisoryResponseDto,
)
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    CanonicalAssemblyInput,
    CanonicalAssemblyResult,
    FiveLeafMerkleBundleSeal,
)
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_linker_diagnostic_contracts import (
    CompilerDiagnosticProposalDto,
)
from src.core.shared_kernel.supply.supply_ops_control_and_pava_contracts import (
    SupplyPavaUiCalibrationCardDto,
    SupplyRecallBlastRadiusReportDto,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    FeedbackInboxTriageRequestDto,
    FeedbackNoteTriageStatus,
    OverlayRebaseReceiptDto,
    OverlayRebaseVerdict,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    FinOpsRetailCalibrationReceiptDto,
    OpenValidityRecallQuoteDto,
    StudioOverviewDto,
)
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook


@runtime_checkable
class EpochReleaseUseCasePort(Protocol):
    """Inbound Driving Port for Preference Curation, `StaticCartridgeLinker` C1..C8 & Baseline Epoch Seal."""

    async def get_active_epoch_header(
        self,
        tenant_id: UUID,
    ) -> dict[str, str] | None: ...

    async def relower_drg_and_preference_packs(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    async def get_preferences_overview(
        self,
        tenant_id: UUID,
        *,
        can_curate_preferences: bool,
        selected_family_code: str | None = None,
        selected_partition: str = "ROOT",
    ) -> JsonObject: ...

    async def update_material_cost_tier(
        self,
        principal: AuthenticatedPrincipal,
        *,
        material_code: str,
        cost_proxy_rank: int,
        material_lexorank: str | None = None,
        lead_time_tier: str | None = None,
        v2_material_multiplier_key: str | None = None,
        rationale: str = "Updated house material cost-proxy tier.",
    ) -> JsonObject: ...

    async def update_slot_option_preference(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        variant_partition_key: str,
        slot_id: str,
        option_code_token: str,
        cost_proxy_rank: int,
        option_lexorank: str | None = None,
        sku_cost_code: str | None = None,
        adder_formula_hook_id: str | None = None,
        lead_time_tier: str | None = None,
        rationale: str = "Updated slot option preference rank.",
    ) -> JsonObject: ...

    async def evaluate_humility_and_preference_what_if(
        self,
        tenant_id: UUID,
        payload: JsonObject,
    ) -> JsonObject: ...

    async def quarantine_graphic_only_families_to_manual_hold(
        self,
        principal: AuthenticatedPrincipal,
        *,
        rationale: str = "Quarantined graphic-only unparsed ordering brochures to manual hold.",
    ) -> JsonObject: ...

    async def resolve_steward_grammar_conflict_ticket(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        rationale: str = "Pinned governing primary catalog grammar signature after Steward review.",
    ) -> JsonObject: ...

    async def verify_candidate_build(
        self,
        tenant_id: UUID,
        *,
        principal: AuthenticatedPrincipal | None = None,
    ) -> tuple[StaticCartridgeLinkerReport, JsonObject]: ...

    async def get_release_overview(
        self,
        tenant_id: UUID,
        *,
        principal: AuthenticatedPrincipal,
    ) -> JsonObject: ...

    async def record_safety_approver_cosign(
        self,
        principal: AuthenticatedPrincipal,
        *,
        rationale: str = "Safety Approver co-signed candidate build for Epoch promotion.",
    ) -> JsonObject: ...

    async def seal_baseline_epoch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_epoch_code: str | None = None,
        rationale: str = "Sealed verified 5-Leaf Merkle Epoch after StaticCartridgeLinker C1..C8 pass.",
        is_emergency_hotfix: bool = False,
        require_cloud_1536d_embeddings: bool | None = None,
        extra_dialect_synonyms: Sequence[tuple[str, str, str, str | None, int, str]] = (),
    ) -> JsonObject: ...

    async def list_compiler_diagnostic_proposals_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        status_filter: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[CompilerDiagnosticProposalDto, ...]: ...

    async def preview_candidate_build_recall_blast_radius_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        min_wal_lsn: str | None = None,
    ) -> SupplyRecallBlastRadiusReportDto: ...

    async def get_supply_pava_calibration_overview_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> SupplyPavaUiCalibrationCardDto: ...

    async def fit_supply_pava_calibration_map_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        min_sample_count: int,
        rationale: str,
    ) -> SupplyPavaUiCalibrationCardDto: ...


@runtime_checkable
class CartridgeAssemblyDrivingPort(Protocol):
    """Single inbound port unifying live PG16 seal, CLI `--export-snapshot`, tenant onboard & studio promotion (`Q-SS-51`)."""

    async def assemble_and_seal_epoch(
        self,
        *,
        principal: AuthenticatedPrincipal,
        assembly_input: CanonicalAssemblyInput,
    ) -> CanonicalAssemblyResult: ...

    async def export_deterministic_snapshot(
        self,
        *,
        assembly_input: CanonicalAssemblyInput,
    ) -> CanonicalAssemblyResult: ...

    async def verify_mounted_bundle_against_epoch(
        self,
        *,
        tenant_id: UUID,
        bundle_bytes: bytes,
        expected_bundle_sha256: str,
        expected_authoritative_root_sha256: str,
    ) -> FiveLeafMerkleBundleSeal: ...

    async def persist_worm_bundle_to_blob_vault_async(
        self,
        *,
        tenant_id: UUID,
        blob_uri: str,
        bundle_bytes: bytes,
        retention_years: int = 7,
    ) -> str: ...


@runtime_checkable
class PrecedentAndCanaryUseCasePort(Protocol):
    """Inbound Driving Port for `DEV_55` Precedent Miner, Masked Canary Gate & Emergency Hotfix Fork."""

    async def seed_eval_split_manifest(
        self,
        tenant_id: UUID,
        *,
        enquiries_dir: str | None = None,
        hash_local_docx_bytes: bool = False,
    ) -> JsonObject: ...

    async def run_dev55_precedent_miner(
        self,
        principal: AuthenticatedPrincipal,
        *,
        additional_archive_paths_probe: Sequence[str] = (),
        additional_records_probe: Sequence[PrecedentSourceRecord] = (),
        candidate_observations_override: Sequence[JsonObject] | None = None,
    ) -> JsonObject: ...

    async def get_precedent_inbox_overview(
        self,
        tenant_id: UUID,
        *,
        principal: AuthenticatedPrincipal | None = None,
    ) -> JsonObject: ...

    async def review_dialect_candidate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        dialect_candidate_id: str,
        decision: str,
        rationale: str = "Catalog Steward reviewed staged DEV_55 buyer dialect candidate.",
    ) -> JsonObject: ...

    async def resolve_brochure_gap_ticket(
        self,
        principal: AuthenticatedPrincipal,
        *,
        gap_ticket_id: str,
        disposition: str,
        resolution_note: str = "Reviewed against physical brochure & historical archive.",
    ) -> JsonObject: ...

    async def evaluate_candidate_build_against_airlocked_holdout(
        self,
        tenant_id: UUID,
        *,
        candidate_build_id: UUID | None = None,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        simulated_candidate_regression_bps: int = 0,
        simulated_safety_violations: int = 0,
        attributing_principal: AuthenticatedPrincipal | None = None,
        allow_airlocked_worker_execution: bool = False,
    ) -> CanaryEvaluationReceipt: ...

    async def get_latest_canary_receipt(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None: ...

    async def enqueue_airlocked_canary_request(
        self,
        principal: AuthenticatedPrincipal,
        *,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        is_emergency_hotfix: bool = False,
        hotfix_target_family: str | None = None,
        lane3_continuation: JsonObject | None = None,
    ) -> JsonObject: ...

    async def promote_canary_verified_epoch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_epoch_code: str | None = None,
        canary_mode: str = "MODE_B1_SYMBOLIC_ONLY_ZERO_LLM",
        rationale: str = "Promoted Canary-Verified Epoch after masked BLIND_HOLDOUT_30 >= 0.00% proof.",
    ) -> JsonObject: ...

    async def set_family_holdback_to_prior_epoch(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        hold_back_to_prior_epoch: bool = True,
    ) -> JsonObject: ...

    async def rebase_cover_page_shifted_brochure(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        prior_pages: Sequence[tuple[int, str]],
        updated_pages: Sequence[tuple[int, str]],
        prior_anchors: Sequence[tuple[str, int, str]],
        prior_artifact_id: UUID | None = None,
        new_artifact_id: UUID | None = None,
    ) -> AnchorShiftRebaseReport: ...

    async def execute_emergency_safety_hotfix_fork(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        scope_tuple_key: str = "ALL_SCOPES",
        test_to_mawp_divisor: Decimal = Decimal("2.0"),
        premise_bbox_sha256: str | None = None,
        rationale: str = "EMERGENCY_SAFETY_HOTFIX_FORK: Immediate safety-divisor tightening on live epoch.",
    ) -> EmergencyHotfixForkReceipt: ...


@runtime_checkable
class CatalogStudioUseCasePort(Protocol):
    """Inbound Driving Port for Reference Desk, Steward Rule Overlays & Three-Lane Epoch Promotion."""

    async def get_or_build_active_reference_pack(
        self,
        tenant_id: UUID,
        *,
        if_none_match_etag: str | None = None,
    ) -> tuple[bool, ClientReferencePackEnvelope, JsonObject | None]: ...

    async def solve_reference_desk_query_async(
        self,
        tenant_id: UUID,
        *,
        omnibox_query: str,
        mode_strict_rfq: bool = True,
        market_channel_code: str = "DOMESTIC_DEFAULT",
        consultant_code: str | None = None,
        buyer_account_code: str | None = None,
        brownfield_intent: str = "FULL_INSTRUMENT_REPLACEMENT",
        hazardous_area: bool = False,
        steam_or_boiler: bool = False,
    ) -> JsonObject: ...

    async def build_safe_clipboard_snippet(
        self,
        tenant_id: UUID,
        *,
        verdict_level: str,
        solved_model_summary: str,
        cited_brochure_pages: Sequence[str],
    ) -> str: ...

    async def create_manual_draft_from_reference_cart(
        self,
        *,
        tenant_id: UUID,
        engineer_entra_oid: UUID,
        root_enquiry_id: str,
        line_items: Sequence[JsonObject],
        market_channel_code: str = "DOMESTIC_DEFAULT",
        consultant_profile_id: UUID | None = None,
        buyer_account_profile_id: UUID | None = None,
    ) -> JsonObject: ...

    async def list_quote_drafts(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
    ) -> Sequence[JsonObject]: ...

    async def list_quote_drafts_async(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
        min_wal_lsn: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def record_quote_override_and_settle_stage(
        self,
        *,
        tenant_id: UUID,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str = "STAGE_S8_ISSUED_WORM",
    ) -> JsonObject: ...

    async def promote_nomination_to_partner_or_global(
        self,
        principal: AuthenticatedPrincipal,
        *,
        nomination_id: UUID,
        target_scope: str,
        partner_code: str | None = None,
        slot_overrides: Mapping[str, str] | None = None,
    ) -> JsonObject: ...

    async def submit_catalog_feedback_note(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        feedback_kind: str,
        note_summary: str,
        deep_link_state_hash: str | None = None,
    ) -> JsonObject: ...

    async def stage_steward_rule_overlay(
        self,
        *,
        tenant_id: UUID,
        proposer_entra_oid: UUID,
        pill_projection: RuleSentencePillProjection,
        authored_via_mode: str = "DIRECT_PILL_BUILDER_RS0",
        human_witness_confirmed: bool,
        resolved_clause_ticket_id: UUID | None = None,
        closed_slot_domains: Mapping[str, Sequence[str]] | None = None,
        roles_exercised: Sequence[str] | None = None,
    ) -> JsonObject: ...

    async def countersign_pending_safety_overlay(
        self,
        *,
        tenant_id: UUID,
        overlay_id: UUID,
        safety_countersigner_entra_oid: UUID,
        safety_auth_age_seconds: int,
    ) -> JsonObject: ...

    async def execute_http_three_lane_epoch_flow(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_flags: JsonObject,
        seal_event_kind: str = "PROMOTE_NEW_EPOCH",
        lane2_action: str = "AUTO",
        expected_candidate_state_sha256: str | None = None,
    ) -> tuple[int, JsonObject]: ...

    async def promote_or_brake_three_lane_epoch(
        self,
        *,
        tenant_id: UUID,
        mutation_profile: BuildSafetyMutationProfile,
        proposer_attestation: ActorSignatureAttestation | None,
        safety_countersigner_attestation: ActorSignatureAttestation | None,
        single_executive_break_glass_enabled: bool = False,
        seal_event_kind: str = "PROMOTE_NEW_EPOCH",
        in_flight_quote_mode: str = "BENIGN_ROUTINE_PIN_PRESERVING",
        actor_principal: AuthenticatedPrincipal | None = None,
    ) -> JsonObject: ...

    def run_check_c9_closure(
        self,
        tenant_id: UUID,
    ) -> tuple[bool, tuple[str, ...]]: ...

    async def get_studio_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    async def get_studio_overview_typed_async(
        self,
        tenant_id: UUID,
    ) -> StudioOverviewDto: ...

    async def triage_feedback_note_to_overlay_async(
        self,
        principal: AuthenticatedPrincipal,
        request: FeedbackInboxTriageRequestDto,
    ) -> tuple[FeedbackNoteTriageStatus, UUID | None]: ...

    async def accept_compiler_diagnostic_proposal_to_overlay_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        expected_family_epoch: int,
        rationale: str,
    ) -> tuple[str, UUID]: ...

    async def list_overlay_rebase_receipts_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        build_id: UUID,
        verdict_filter: OverlayRebaseVerdict | None = None,
    ) -> tuple[OverlayRebaseReceiptDto, ...]: ...

    async def generate_copilot_rule_draft(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        allowed_numeric_vars: Mapping[str, str],
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection: ...

    async def generate_copilot_rule_draft_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        allowed_numeric_vars: Mapping[str, str],
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection: ...

    async def answer_grounded_advisory_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request_dto: SupplyAdvisoryRequestDto,
    ) -> tuple[SupplyAdvisoryResponseDto, str]: ...

    async def get_draft_reference_pack_preview_async(
        self,
        principal: AuthenticatedPrincipal,
    ) -> JsonObject: ...

    async def build_veto_advisory_snippet_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        veto_reason_summary: str,
        cited_brochure_pages: Sequence[str],
    ) -> JsonObject: ...

    async def list_my_feedback_notes_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        limit: int = 50,
    ) -> tuple[JsonObject, ...]: ...

    async def preview_feedback_note_fix_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        feedback_note_id: UUID,
        proposed_rule_summary: str,
    ) -> JsonObject: ...

    async def list_brochures_lifecycle_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        limit: int = 100,
    ) -> tuple[JsonObject, ...]: ...


@runtime_checkable
class TenantGovernanceAndFinOpsUseCasePort(Protocol):
    """Inbound Driving Port for Multi-Tenant Onboarding, Band-B Policies, Warm-Ring Rollback & FinOps."""

    async def get_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    def onboard_tenant(
        self,
        *,
        tenant_id: UUID,
        tenant_slug: str,
        display_name: str,
        home_jurisdiction_code: str = "IN",
        default_market_channel_code: str = "DOMESTIC_DEFAULT",
        corporate_letterhead_title: str = "",
        families_spec: Sequence[JsonObject] | None = None,
        lenses_spec: Sequence[MarketChannelLensSpec] | None = None,
    ) -> JsonObject: ...

    async def onboard_tenant_async(
        self,
        *,
        tenant_id: UUID,
        tenant_slug: str,
        display_name: str,
        home_jurisdiction_code: str = "IN",
        default_market_channel_code: str = "DOMESTIC_DEFAULT",
        corporate_letterhead_title: str = "",
        families_spec: Sequence[JsonObject] | None = None,
        lenses_spec: Sequence[MarketChannelLensSpec] | None = None,
    ) -> JsonObject: ...

    async def upsert_band_b_tenant_policy(
        self,
        *,
        tenant_id: UUID,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload: JsonObject,
        actor_oid: UUID | None = None,
        actor_display_name: str = "Catalog Steward",
    ) -> JsonObject: ...

    async def upsert_scenario_skill_playbook(
        self,
        *,
        tenant_id: UUID,
        playbook: ContractedSkillPlaybook,
        actor_oid: UUID | None = None,
    ) -> JsonObject: ...

    async def register_or_escalate_formula_expression(
        self,
        *,
        tenant_id: UUID,
        family_code: str,
        formula_code: str,
        display_label: str,
        output_var_key: str,
        output_unit_symbol: str,
        output_si_exponents: Sequence[int],
        variables: Sequence[JsonObject],
        root_dict: JsonObject,
        provenance_anchor_id: str,
        source_equation_excerpt: str = "",
        witness_verified_by_human: bool = True,
        actor_oid: UUID | None = None,
    ) -> JsonObject: ...

    def list_open_validity_recall_radar_quotes(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date | None = None,
    ) -> Sequence[JsonObject]: ...

    async def list_open_validity_recall_radar_quotes_async(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date | None = None,
    ) -> tuple[OpenValidityRecallQuoteDto, ...]: ...

    def assert_quote_plane_mount_healthy(
        self,
        tenant_id: UUID,
    ) -> None: ...

    def trigger_safety_recall_on_family(
        self,
        tenant_id: UUID,
        family_code: str,
        bad_epoch_id: str | None = None,
    ) -> None: ...

    async def execute_governed_warm_ring_rollback(
        self,
        principal: AuthenticatedPrincipal,
        *,
        target_epoch_id: str,
        emergency_safety_brake: bool = False,
        lane2_action: str = "AUTO",
    ) -> tuple[int, JsonObject]: ...

    def evaluate_draft_commit_fence(
        self,
        *,
        tenant_id: UUID,
        quote_pinned_activation_seq: int,
        lines: Sequence[JsonObject],
    ) -> QuoteCommitEpochFenceVerdict: ...

    async def evaluate_draft_commit_fence_async(
        self,
        *,
        tenant_id: UUID,
        quote_pinned_activation_seq: int,
        lines: Sequence[JsonObject],
    ) -> QuoteCommitEpochFenceVerdict: ...

    async def query_hybrid_retrieval_async(
        self,
        *,
        tenant_id: UUID,
        query_text: str,
        market_channel_code: str | None = None,
        top_k: int = 5,
    ) -> tuple[JsonObject, ...]: ...

    def estimate_and_check_batch_finops(
        self,
        *,
        tenant_id: UUID,
        uncached_ocr_page_count: int,
        cached_ocr_page_count: int,
        vision_sieve_triggered_slice_count: int,
        guild_cegar_slice_count: int,
        is_lane3_emergency_safety_hotfix: bool = False,
    ) -> SupplyFinOpsGateVerdict: ...

    async def estimate_and_check_batch_finops_async(
        self,
        *,
        tenant_id: UUID,
        uncached_ocr_page_count: int,
        cached_ocr_page_count: int,
        vision_sieve_triggered_slice_count: int,
        guild_cegar_slice_count: int,
        is_lane3_emergency_safety_hotfix: bool = False,
    ) -> SupplyFinOpsGateVerdict: ...

    async def apply_signed_finops_topup(
        self,
        *,
        tenant_id: UUID,
        entra_tid: UUID,
        actor_oid: UUID,
        actor_display_name: str,
        roles_exercised: tuple[str, ...],
        token_uti: str,
        auth_mode: str,
        new_monthly_ceiling_micro_inr: int,
        reason: str,
    ) -> JsonObject: ...

    async def sync_and_calibrate_finops_retail_rates(
        self,
        *,
        tenant_id: UUID,
        billing_period_yyyymm: str,
        retail_payload_override: JsonObject | None = None,
        cost_management_billed_total_inr: Decimal | None = None,
        csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
        next_version_number: int = 2,
    ) -> JsonObject: ...

    async def sync_and_calibrate_finops_retail_rates_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        billing_period_yyyymm: str,
        retail_payload_override: JsonObject | None = None,
        cost_management_billed_total_inr: Decimal | None = None,
        csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
        next_version_number: int = 2,
    ) -> tuple[FinOpsRetailCalibrationReceiptDto, str]: ...

    async def transition_notary_key_state_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        key_id: str,
        new_state: str,
        rationale: str,
    ) -> tuple[str, str]: ...

    async def list_vertical_pack_bindings_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> tuple[StratumBetaPackPin, ...]: ...

    async def bind_vertical_pack_dual_key_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        secondary_proposer_oid: UUID,
        pack_code: str,
        pack_version: str,
        rationale: str,
    ) -> tuple[StratumBetaPackPin, str]: ...

    async def mutate_supply_compilation_brake_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        engaged: bool,
        reason_code: str,
        rationale: str,
    ) -> tuple[bool, str]: ...

    async def list_supply_governance_proposals_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status_filter: SupplyProposalStatus | None = None,
        limit: int = 50,
    ) -> tuple[SupplyGovernanceProposalRecord, ...]: ...

    async def create_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_kind: SupplyProposalKind,
        target_ref: str,
        premise_state_sha256: str,
        payload_json: str,
        justification: str,
        ttl_hours: int = 24,
    ) -> tuple[SupplyGovernanceProposalRecord, str]: ...

    async def countersign_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersign_note: str = "",
    ) -> tuple[SupplyGovernanceProposalRecord, str]: ...

    async def reject_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        reject_reason: str,
    ) -> tuple[SupplyGovernanceProposalRecord, str]: ...


__all__: tuple[str, ...] = (
    "CartridgeAssemblyDrivingPort",
    "CatalogStudioUseCasePort",
    "EpochReleaseUseCasePort",
    "PrecedentAndCanaryUseCasePort",
    "SupplyGovernanceProposalRecord",
    "SupplyProposalKind",
    "SupplyProposalStatus",
    "TenantGovernanceAndFinOpsUseCasePort",
)

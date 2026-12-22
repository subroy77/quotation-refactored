"""Ring 3A Driven Repository Ports for Safety Compilation, Epoch Release & Tenant Governance.

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` SQL/SDK imports, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import PdfSpatialAnchorRecord
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    SpatialProvenanceRef,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    CompiledClearanceMatrixAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    CompiledStatutoryHypergraphAST,
    StatutoryCertificateRecord,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
)
from src.core.contexts.catalog_stewardship.studio_curation.preference_tiebreaker import (
    MaterialCostProxyTier,
    SlotOptionPreferenceEntry,
)
from src.core.shared_kernel.identity_and_governance import GovernanceLane
from src.core.shared_kernel.primitives import JsonObject, JsonValue
from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import (
    Regime6PartitionCutoverReceipt,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    BandBPolicyUpsertReceiptDto,
    FinOpsBudgetStateDto,
    FinOpsRetailCalibrationReceiptDto,
    FinOpsTopupReceiptDto,
    OpenValidityRecallQuoteDto,
    TenantOnboardingReceiptDto,
    WarmRingRollbackOutcomeDto,
)
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook


@dataclass(frozen=True, slots=True)
class HydrotestDivisorQueueItem:
    """Queue item representing an unpinned or ratified hydrotest-to-MAWP safety divisor."""

    family_code: str
    scope_tuple_key: str
    printed_test_pressure_bar_g: Decimal
    normative_min_divisor: Decimal
    pinned_divisor: Decimal | None
    derived_mawp_bar_g: Decimal | None
    status: str
    premise_bbox_sha256: str = ""
    rationale: str = ""
    raw_test_pressure_label: str = ""
    provenance: SpatialProvenanceRef | None = None
    variant_partition_key: str = "ROOT"

    @property
    def raw_test_pressure_bar_g(self) -> str:
        return str(self.printed_test_pressure_bar_g)

    @property
    def recommended_min_divisor(self) -> str:
        return str(self.normative_min_divisor)

    def to_dict(self) -> dict[str, JsonValue]:
        label = self.raw_test_pressure_label
        if not label:
            kgf_est = (self.printed_test_pressure_bar_g / Decimal("0.980665")).quantize(Decimal("0.01"))
            kgf_str = str(kgf_est.normalize()) if kgf_est == kgf_est.to_integral_value() else str(kgf_est)
            label = f"{kgf_str} kgf/cm2"
        prov_val: dict[str, JsonValue] | None
        if self.provenance is None:
            prov_val = None
        elif isinstance(self.provenance, SpatialProvenanceRef):
            prov_val = self.provenance.to_dict()
        else:
            prov_val = dict(self.provenance)
        return {
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "scope_tuple_key": self.scope_tuple_key,
            "printed_test_pressure_bar_g": str(self.printed_test_pressure_bar_g),
            "raw_test_pressure_bar_g": str(self.printed_test_pressure_bar_g),
            "raw_test_pressure_label": label,
            "normative_min_divisor": str(self.normative_min_divisor),
            "recommended_min_divisor": str(self.normative_min_divisor),
            "pinned_divisor": str(self.pinned_divisor) if self.pinned_divisor is not None else None,
            "derived_mawp_bar_g": str(self.derived_mawp_bar_g) if self.derived_mawp_bar_g is not None else None,
            "status": self.status,
            "premise_bbox_sha256": self.premise_bbox_sha256,
            "rationale": self.rationale,
            "provenance": prov_val,
        }


@runtime_checkable
class SafetyCompilerRepositoryPort(Protocol):
    """Driven Port: Persists `Stratum-beta` pack ratifications, hydrotest divisors, certs, and lowered safety ASTs."""

    async def load_ratified_pack_codes(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]: ...

    async def save_ratified_packs(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display: str,
        pack_records: Sequence[JsonObject],
        rationale: str,
    ) -> JsonObject: ...

    async def load_hydrotest_divisor_pins(
        self,
        tenant_id: UUID,
    ) -> dict[tuple[str, str], JsonObject]: ...

    async def upsert_hydrotest_divisor_pin(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        scope_tuple_key: str,
        test_to_mawp_divisor: Decimal,
        premise_bbox_sha256: str,
        rationale: str,
        override_p_max_bar_g: Decimal | None = None,
    ) -> JsonObject: ...

    async def load_physics_conflict_resolutions(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]: ...

    async def upsert_physics_conflict_resolution(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        ticket_id: str,
        chosen_t_max_c: Decimal | None,
        rationale: str,
    ) -> JsonObject: ...

    async def list_statutory_certificates(
        self,
        tenant_id: UUID,
    ) -> tuple[StatutoryCertificateRecord, ...]: ...

    async def upsert_statutory_certificate_record(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        certificate: StatutoryCertificateRecord,
    ) -> StatutoryCertificateRecord: ...

    async def save_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None,
        pt_asts: Mapping[tuple[str, str], CompiledFamilyPTEnvelopeAST],
        corrosion_asts: Mapping[tuple[str, str], CompiledCorrosionMatrixAST],
        clearance_asts: Mapping[tuple[str, str], CompiledClearanceMatrixAST],
        statutory_asts: Mapping[tuple[str, str], CompiledStatutoryHypergraphAST],
    ) -> dict[str, int]: ...

    async def load_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> (
        tuple[
            dict[tuple[str, str], CompiledFamilyPTEnvelopeAST],
            dict[tuple[str, str], CompiledCorrosionMatrixAST],
            dict[tuple[str, str], CompiledClearanceMatrixAST],
            dict[tuple[str, str], CompiledStatutoryHypergraphAST],
        ]
        | None
    ): ...

    async def save_hydrotest_queue_metadata(
        self,
        tenant_id: UUID,
        *,
        divisor_queue: Sequence[HydrotestDivisorQueueItem],
    ) -> int: ...

    async def load_cold_hydrotest_divisor_queue(
        self,
        tenant_id: UUID,
        *,
        divisor_pins: Mapping[tuple[str, str], JsonObject] | None = None,
    ) -> tuple[HydrotestDivisorQueueItem, ...]: ...

    async def load_family_source_anchors(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        source_slices: Sequence[JsonObject] = (),
    ) -> tuple[JsonObject, ...]: ...


@runtime_checkable
class EpochReleaseRepositoryPort(Protocol):
    """Driven Port: Persists material cost tiers, slot preferences, grammar conflict pins, and sealed 5-Leaf epochs."""

    async def get_active_epoch_header(
        self,
        tenant_id: UUID,
    ) -> dict[str, str] | None: ...

    async def list_material_cost_tiers(
        self,
        tenant_id: UUID,
    ) -> tuple[MaterialCostProxyTier, ...]: ...

    async def upsert_material_cost_tier(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        tier: MaterialCostProxyTier,
        rationale: str,
    ) -> MaterialCostProxyTier: ...

    async def list_slot_option_preferences(
        self,
        tenant_id: UUID,
        *,
        family_code: str | None = None,
        variant_partition_key: str | None = None,
    ) -> tuple[SlotOptionPreferenceEntry, ...]: ...

    async def upsert_slot_option_preference(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        entry: SlotOptionPreferenceEntry,
        rationale: str,
    ) -> SlotOptionPreferenceEntry: ...

    async def list_quarantined_graphic_families(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]: ...

    async def save_quarantined_graphic_families(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_codes: Sequence[str],
        rationale: str,
    ) -> tuple[str, ...]: ...

    async def load_grammar_conflict_resolutions(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]: ...

    async def save_grammar_conflict_resolution(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        ticket_id: str,
        rationale: str,
        resolution_payload: JsonObject,
    ) -> JsonObject: ...

    async def record_safety_approver_build_cosign(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        actor_oid: UUID,
        actor_display: str,
        rationale: str,
        auth_age_seconds: int = 0,
        candidate_merkle_root_sha256: str | None = None,
    ) -> JsonObject: ...

    async def get_safety_approver_build_cosign(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
    ) -> JsonObject | None: ...

    async def commit_sealed_catalog_epoch(
        self,
        tenant_id: UUID,
        *,
        epoch_code: str,
        build_id: UUID,
        merkle_root_sha256: str,
        leaf_digests: Mapping[str, str],
        actor_oid: UUID,
        rationale: str,
        is_emergency_hotfix: bool = False,
        extra_metadata: JsonObject | None = None,
    ) -> JsonObject: ...

    async def list_active_skill_playbooks(
        self,
        tenant_id: UUID,
    ) -> tuple[ContractedSkillPlaybook, ...]: ...

    async def persist_drg_and_preference_packs(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID,
        drg_tables: Sequence[JsonObject],
        preference_pack_json: str,
        material_tiers: Sequence[MaterialCostProxyTier] = (),
        fluid_profiles: Sequence[JsonObject] = (),
        hazard_lexemes: Sequence[JsonObject] = (),
        fouling_limits: Sequence[JsonObject] = (),
        app_family_ranks: Sequence[JsonObject] = (),
    ) -> int: ...

    async def rotate_new_copy_on_write_build_async(
        self,
        tenant_id: UUID,
        *,
        source_build_id: UUID | None = None,
    ) -> UUID: ...

    async def seal_epoch_with_detached_regime6_cutover(
        self,
        tenant_id: UUID,
        *,
        epoch_code: str,
        build_id: UUID,
        merkle_root_sha256: str,
        actor_oid: UUID,
        rationale: str,
    ) -> Regime6PartitionCutoverReceipt: ...


@runtime_checkable
class TenantGovernanceRepositoryPort(Protocol):
    """Driven Port: Persists tenant onboarding, Band-B policies, skill playbooks, formulas, rollback & FinOps."""

    async def get_tenant_profile(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None: ...

    async def persist_tenant_onboarding(
        self,
        tenant_id: UUID,
        *,
        tenant_slug: str,
        display_name: str,
        home_jurisdiction_code: str,
        default_market_channel_code: str,
        corporate_letterhead_title: str,
        profile_payload: JsonObject,
        actor_oid: UUID | None = None,
    ) -> JsonObject: ...

    async def list_band_b_policies(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]: ...

    async def upsert_band_b_policy(
        self,
        tenant_id: UUID,
        *,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload: JsonObject,
        actor_oid: UUID | None = None,
        actor_display_name: str = "",
    ) -> JsonObject: ...

    async def list_skill_playbooks(
        self,
        tenant_id: UUID,
    ) -> tuple[ContractedSkillPlaybook, ...]: ...

    async def upsert_skill_playbook(
        self,
        tenant_id: UUID,
        *,
        playbook: ContractedSkillPlaybook,
        actor_oid: UUID | None = None,
    ) -> JsonObject: ...

    async def list_formula_expressions(
        self,
        tenant_id: UUID,
        *,
        family_code: str | None = None,
    ) -> tuple[JsonObject, ...]: ...

    async def upsert_formula_expression(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        formula_code: str,
        payload: JsonObject,
        actor_oid: UUID | None = None,
    ) -> JsonObject: ...

    async def list_open_validity_quotes_for_recall(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date,
    ) -> tuple[JsonObject, ...]: ...

    async def record_family_safety_recall(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        bad_epoch_id: str | None = None,
        actor_oid: UUID | None = None,
    ) -> None: ...

    async def execute_warm_ring_epoch_rollback(
        self,
        tenant_id: UUID,
        *,
        target_epoch_id: str,
        actor_oid: UUID,
        emergency_safety_brake: bool,
        reason: str,
    ) -> JsonObject: ...

    async def get_finops_budget_state(
        self,
        tenant_id: UUID,
    ) -> JsonObject: ...

    async def apply_finops_ceiling_topup(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display_name: str,
        new_monthly_ceiling_micro_inr: int,
        reason: str,
        worm_event_id: str | None = None,
    ) -> JsonObject: ...

    async def save_calibrated_finops_retail_rates(
        self,
        tenant_id: UUID,
        *,
        billing_period_yyyymm: str,
        version_number: int,
        calibration_payload: JsonObject,
    ) -> JsonObject: ...

    async def get_tenant_profile_typed_async(
        self,
        tenant_id: UUID,
    ) -> TenantOnboardingReceiptDto | None: ...

    async def persist_tenant_onboarding_typed_async(
        self,
        tenant_id: UUID,
        *,
        receipt: TenantOnboardingReceiptDto,
    ) -> TenantOnboardingReceiptDto: ...

    async def list_open_validity_recall_quotes_async(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date,
    ) -> tuple[OpenValidityRecallQuoteDto, ...]: ...

    async def list_recalled_family_codes_async(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]: ...

    async def list_discontinued_family_codes_async(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]: ...

    async def get_tenant_market_lens_async(
        self,
        tenant_id: UUID,
    ) -> str | None: ...

    async def get_finops_budget_state_typed_async(
        self,
        tenant_id: UUID,
    ) -> FinOpsBudgetStateDto: ...

    async def apply_finops_ceiling_topup_typed_async(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display_name: str,
        new_monthly_ceiling_micro_inr: int,
        reason: str,
        worm_event_id: str | None = None,
    ) -> FinOpsTopupReceiptDto: ...

    async def upsert_band_b_policy_typed_async(
        self,
        tenant_id: UUID,
        *,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload_json: str,
        actor_oid: UUID,
    ) -> BandBPolicyUpsertReceiptDto: ...

    async def execute_warm_ring_epoch_rollback_typed_async(
        self,
        tenant_id: UUID,
        *,
        target_epoch_id: str,
        actor_oid: UUID,
        emergency_safety_brake: bool,
        reason: str,
    ) -> WarmRingRollbackOutcomeDto: ...

    async def save_calibrated_finops_retail_rates_typed_async(
        self,
        tenant_id: UUID,
        *,
        billing_period_yyyymm: str,
        version_number: int,
        calibrated_meter_count: int,
        calibration_payload_sha256: str,
    ) -> FinOpsRetailCalibrationReceiptDto: ...

    async def persist_notary_key_lifecycle_state_async(
        self,
        tenant_id: UUID,
        *,
        key_id: str,
        public_key_hex: str,
        lifecycle_state: str,
    ) -> None: ...


@runtime_checkable
class SupportsPersistedBuildFlagPort(Protocol):
    """Canonical structural build-persistence flag check replacing `_SupportsPersistedBuildFlag` (`BUG-20`)."""

    is_persisted_build: bool


@runtime_checkable
class CatalogFamilySourceAnchorsPort(Protocol):
    """Canonical family source-anchor loader replacing `_SupportsLoadAnchorsRepo` (`BUG-20`)."""

    async def load_family_source_anchors(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str,
        source_slices: Sequence[Mapping[str, object]],
    ) -> Sequence[PdfSpatialAnchorRecord]: ...


@runtime_checkable
class HydrotestQueueMetadataPort(Protocol):
    """Canonical hydrotest queue saver replacing `_SupportsSaveHydrotestQueueRepo` (`BUG-20`)."""

    async def save_hydrotest_queue_metadata(
        self,
        tenant_id: UUID,
        *,
        divisor_queue: Sequence[HydrotestDivisorQueueItem],
    ) -> object: ...


@runtime_checkable
class ColdHydrotestQueueReadPort(Protocol):
    """Canonical cold hydrotest queue loader replacing `_SupportsLoadColdQueueRepo` (`BUG-20`)."""

    async def load_cold_hydrotest_divisor_queue(
        self,
        tenant_id: UUID,
        *,
        divisor_pins: Mapping[tuple[str, str], Mapping[str, object]],
    ) -> Sequence[HydrotestDivisorQueueItem]: ...


@runtime_checkable
class SyncTenantOnboardingCachePort(Protocol):
    """Canonical sync onboarding cache protocol replacing `_SyncTenantOnboardingCachePort` (`BUG-20`)."""

    def has_tenant_initialized_sync(self, tenant_id: UUID, tenant_slug: str | None = None) -> bool: ...
    def cache_tenant_onboarding_sync(self, tenant_id: UUID, profile: JsonObject) -> None: ...


@runtime_checkable
class SyncRecallRadarPort(Protocol):
    """Canonical sync recall-radar protocol replacing `_SyncRecallRadarPort` (`BUG-20`)."""

    def list_open_validity_quotes_sync(
        self, tenant_id: UUID, *, evaluation_date: date | None = None
    ) -> Sequence[Mapping[str, object]]: ...
    def get_recalled_families_sync(self, tenant_id: UUID) -> frozenset[str]: ...
    def get_discontinued_families_sync(self, tenant_id: UUID) -> frozenset[str]: ...
    def record_family_safety_recall_sync(
        self, tenant_id: UUID, family_code: str, bad_epoch_id: str | None = None
    ) -> None: ...


@runtime_checkable
class SyncMarketLensLookupPort(Protocol):
    """Canonical sync market-lens lookup protocol replacing `_SyncMarketLensLookupPort` (`BUG-20`)."""

    def get_market_lens_sync(
        self, tenant_id: UUID, channel_code: str
    ) -> JsonObject | MarketChannelLensSpec | None: ...


@runtime_checkable
class SyncFinOpsBudgetStatePort(Protocol):
    """Canonical sync FinOps budget-state lookup protocol replacing `_SyncFinOpsBudgetStatePort` (`BUG-20`)."""

    def get_finops_budget_state_sync(self, tenant_id: UUID) -> Mapping[str, object]: ...


class RollbackGateVerdictLike(Protocol):
    """Canonical rollback-gate verdict structural contract promoted from `tenant_governance_and_finops_use_case.py` (`BUG-20`)."""

    @property
    def allowed(self) -> bool: ...
    @property
    def rejection_code(self) -> str | None: ...
    @property
    def required_lane(self) -> GovernanceLane: ...
    @property
    def next_monotonic_activation_seq(self) -> int: ...


@runtime_checkable
class SyncWarmRingRollbackPort(Protocol):
    """Canonical sync warm-ring rollback protocol replacing `_SyncWarmRingRollbackPort` (`BUG-20`)."""

    def rollback_to_warm_epoch(
        self,
        *,
        tenant_id: UUID,
        target_epoch_id: str,
        emergency_safety_brake: bool,
        lane2_distinct_cosigned: bool,
    ) -> tuple[RollbackGateVerdictLike, int]: ...


__all__: tuple[str, ...] = (
    "CatalogFamilySourceAnchorsPort",
    "ColdHydrotestQueueReadPort",
    "EpochReleaseRepositoryPort",
    "HydrotestDivisorQueueItem",
    "HydrotestQueueMetadataPort",
    "RollbackGateVerdictLike",
    "SafetyCompilerRepositoryPort",
    "SupportsPersistedBuildFlagPort",
    "SyncFinOpsBudgetStatePort",
    "SyncMarketLensLookupPort",
    "SyncRecallRadarPort",
    "SyncTenantOnboardingCachePort",
    "SyncWarmRingRollbackPort",
    "TenantGovernanceRepositoryPort",
)

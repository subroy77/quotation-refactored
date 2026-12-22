"""Ring 3B Stateless Use Case: Multi-Tenant Governance, Switchgear & FinOps (`tenant_governance_and_finops_use_case.py`).

Implements `TenantGovernanceAndFinOpsUseCasePort` over `TenantGovernanceRepositoryPort`,
`CartridgeBundleArchivePort`, `ZeroHistoryCrucibleRunnerPort`, `DirectCatalogJobWakeupPort`,
and `GovernanceWormNotaryPort` (`0` SQL, `0` adapter imports, `0` floats, `0` in-memory dicts,
`0` auto-seeding of Tenant #1, `LookupError('TENANT_NOT_ONBOARDED')` on unknown tenants).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from uuid import UUID, uuid4

from src.core.shared_kernel.demand.demand_finops_parity_contracts import (
    CalibratedRateCardRegistrationCommand,
    DEFAULT_RETAIL_CALIBRATION_SOURCE,
)
from src.core.shared_kernel.supply.supply_finops_and_metrology_contracts import (
    SUPPLY_DAILY_SOFT_CAP_MICRO_INR,
    SUPPLY_PER_BATCH_CAP_MICRO_INR,
    SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR,
)
from src.core.shared_kernel.supply.supply_genome_contracts import StratumBetaPackPin
from src.core.shared_kernel.supply.supply_ops_control_and_pava_contracts import (
    SUPPLY_BRAKE_ENGAGE_MAX_AUTH_AGE_SECONDS,
    SUPPLY_BRAKE_MAX_RATIONALE_CHARS,
    SUPPLY_BRAKE_MIN_RATIONALE_CHARS,
    SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    WormNotarySignatureRequiredError,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    FinOpsRetailCalibrationReceiptDto,
    OpenValidityRecallQuoteDto,
)
from src.core.shared_kernel.supply.supply_vertical_pack_contracts import (
    STRATUM_BETA_RATIFICATION_REASON_CODE,
    SignedVerticalPackEnvelope,
)

from src.core.contexts.catalog_stewardship.epoch_release.bitemporal_epoch_switchgear import (
    QuoteCommitEpochFenceVerdict,
    QuoteLineActiveEpochCheck,
    evaluate_quote_commit_epoch_fence,
    is_issued_s8_quote_in_recall_radar_window,
)
from src.core.contexts.catalog_stewardship.epoch_release.canary_causal_attribution import (
    build_canary_causal_vault_receipt,
)
from src.core.contexts.catalog_stewardship.epoch_release.epoch_seal_verifier import (
    CartridgeMountHealthState,
    EpochPromotionSealEnvelope,
    NotaryKeyRecord,
    recompute_five_leaf_merkle_root,
)
from src.core.contexts.catalog_stewardship.epoch_release.release_rollout_gate import (
    verify_check_c10_market_channel_lens_closure,
)
from src.core.contexts.catalog_stewardship.epoch_release.warm_epoch_rollback import (
    WarmEpochBankDescriptor,
    evaluate_rollback_eligibility_and_lane,
)
from src.core.contexts.catalog_stewardship.epoch_release.zero_history_family_crucible import (
    ZeroHistoryFamilyCrucibleScorecard,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
    TenantBootstrapProfile,
    apply_partner_model_prefix_rebrand,
)
from src.core.contexts.catalog_stewardship.studio_curation.tenant_policy_plane import (
    BandBPolicyDomainCanonical,
    ValidatedBandBPolicyRecord,
    compute_leaf_policy_bundle_sha256,
    validate_and_seal_band_b_policy,
)
from src.core.contexts.platform_operations.finops_budget_governor import (
    DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR,
    DEFAULT_MONTHLY_CEILING_MICRO_INR,
    MICRO_INR_PER_INR,
    SupplyFinOpsGateVerdict,
    estimate_batch_admission_cost_micro_inr,
    evaluate_supply_finops_gate,
)
from src.core.contexts.platform_operations.turnaround_sla_governor import (
    SupplyTurnaroundTier,
    evaluate_stop_clock_sla,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    ArmSkuUsageHoursSample,
    CartridgeBundleArchivePort,
    CatalogRetrievalPort,
    CatalogRetrievalQuery,
    CostManagementActualsPort,
    DirectCatalogJobWakeupPort,
    PricingRetailMetersPort,
    ZeroHistoryCrucibleRunnerPort,
)
from src.core.ports.driven.catalog_domain_repository_ports import (
    RollbackGateVerdictLike,
    SyncFinOpsBudgetStatePort,
    SyncMarketLensLookupPort,
    SyncRecallRadarPort,
    SyncTenantOnboardingCachePort,
    SyncWarmRingRollbackPort,
    TenantGovernanceRepositoryPort,
)
from src.core.ports.driven.normative_pack_authoring_ports import (
    NormativePackReleaseCompilerPort,
    TenantNormativePackReleaseRepositoryPort,
    compute_candidate_pack_diff_for_tenant_async,
)
from src.core.ports.driven.rule_graph_ports import CPQRuleGraphPort
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CrossSliceJoinLifecycleDrivingPort,
    SafetyStandardsUseCasePort,
)
from src.core.ports.driven.platform_observability_and_ops_ports import (
    AtomicSafetyRecallSpec,
    AtomicVerticalPackBindingSpec,
    SupplyCompilationBrakeRepositoryPort,
    SupplyGovernanceProposalRecord,
    SupplyGovernanceProposalRepositoryPort,
    SupplyProposalKind,
    SupplyProposalStatus,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.wall1_commercial_scrubber import assert_wall1_commercial_free
from src.core.ports.driven.unit_of_work_and_security_ports import (
    AutonomyGovernanceRepositoryPort,
    NormativeStandardsPackPort,
)
from src.core.ports.driving.epoch_governance_driving_ports import (
    CatalogStudioUseCasePort,
    EpochReleaseUseCasePort,
    TenantGovernanceAndFinOpsUseCasePort,
)
from src.core.shared_kernel.identity_and_governance import (
    ActorSignatureAttestation,
    AuthenticatedPrincipal,
    BuildSafetyMutationProfile,
    GovernanceLane,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SupplyRole,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.worm_ledger import (
    NotaryKeyLifecycleState,
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.systems.formula_expression_engine import (
    DimensionalExponentVector,
    FormulaExpressionSpec,
    FormulaInputVariableSpec,
    UnregisteredTranscendentalOperatorError,
    build_third_order_operator_synthesis_handoff,
    parse_formula_ast_node,
    synthesize_formula_four_point_witnesses,
)
from src.core.systems.skill_playbook_engine import (
    ContractedSkillPlaybook,
    verify_check_c11_hoare_skill_subtyping_closure,
)


@dataclass(slots=True)
class _LlmBucket:
    sku_label: str
    uncached: int = 0
    cached: int = 0
    out: int = 0


def _sign_seal_envelope_bytes(
    *,
    worm_notary: GovernanceWormNotaryPort,
    environment_issuer_id: str,
    tenant_id_str: str,
    cartridge_epoch_id: str,
    activation_seq: int,
    leaf_ont_sha256: str,
    leaf_policy_sha256: str,
    leaf_workflow_sha256: str,
    leaf_pref_val_sha256: str,
    leaf_crucible_sha256: str,
) -> tuple[NotaryKeyRecord, bytes]:
    merkle_root = recompute_five_leaf_merkle_root(
        leaf_ont_sha256=leaf_ont_sha256,
        leaf_policy_sha256=leaf_policy_sha256,
        leaf_workflow_sha256=leaf_workflow_sha256,
        leaf_pref_val_sha256=leaf_pref_val_sha256,
        leaf_crucible_sha256=leaf_crucible_sha256,
    )
    temp_env = EpochPromotionSealEnvelope(
        tenant_id=tenant_id_str,
        cartridge_epoch_id=cartridge_epoch_id,
        activation_seq=activation_seq,
        environment_issuer_id=environment_issuer_id,
        notary_key_id=worm_notary.active_key_id,
        leaf_ont_sha256=leaf_ont_sha256,
        leaf_policy_sha256=leaf_policy_sha256,
        leaf_workflow_sha256=leaf_workflow_sha256,
        leaf_pref_val_sha256=leaf_pref_val_sha256,
        leaf_crucible_sha256=leaf_crucible_sha256,
        merkle_root_sha256=merkle_root,
        ed25519_signature_hex="0" * 128,
    )
    notary_key_id, pub_hex, sig_hex = worm_notary.sign_jcs_payload_raw(
        temp_env.canonical_signing_bytes()
    )
    key_record = NotaryKeyRecord(
        key_id=notary_key_id,
        public_key_hex=pub_hex,
        lifecycle_state=NotaryKeyLifecycleState.ACTIVE,
        environment_issuer_id=environment_issuer_id,
    )
    sig_bytes = json.dumps(
        {
            "activation_seq": activation_seq,
            "cartridge_epoch_id": cartridge_epoch_id,
            "ed25519_signature_hex": sig_hex,
            "environment_issuer_id": environment_issuer_id,
            "leaf_crucible_sha256": leaf_crucible_sha256,
            "leaf_ont_sha256": leaf_ont_sha256,
            "leaf_policy_sha256": leaf_policy_sha256,
            "leaf_pref_val_sha256": leaf_pref_val_sha256,
            "leaf_workflow_sha256": leaf_workflow_sha256,
            "merkle_root_sha256": merkle_root,
            "notary_key_id": notary_key_id,
            "tenant_id": tenant_id_str,
        },
        sort_keys=True,
    ).encode("utf-8")
    return key_record, sig_bytes


class _WarmRingEpochHydrator(ABC):
    """Structural ABC checking PG16 warm-ring hydration capability (`0` rogue Protocol / `0` getattr)."""

    @abstractmethod
    def hydrate_warm_ring_from_sealed_epochs(
        self,
        tenant_id: UUID,
        epoch_rows: Sequence[Mapping[str, object]],
    ) -> list[JsonObject]: ...

    @classmethod
    def __subclasshook__(cls, candidate: type) -> bool:
        if cls is _WarmRingEpochHydrator:
            return any(
                "hydrate_warm_ring_from_sealed_epochs" in base.__dict__
                for base in candidate.__mro__
            )
        return NotImplemented


class _AvailableVerticalPacksProvider(ABC):
    """Structural ABC checking Stratum-beta available vertical pack discovery (`0` rogue Protocol / `0` getattr)."""

    @abstractmethod
    def list_available_vertical_packs(
        self,
    ) -> tuple[SignedVerticalPackEnvelope, ...]: ...

    @classmethod
    def __subclasshook__(cls, candidate: type) -> bool:
        if cls is _AvailableVerticalPacksProvider:
            return any(
                "list_available_vertical_packs" in base.__dict__
                for base in candidate.__mro__
            )
        return NotImplemented


def _lens_from_dict(raw: Mapping[str, object]) -> MarketChannelLensSpec:
    rebrands = tuple(
        (str(pair[0]), str(pair[1]))
        for pair in (raw.get("partner_rebrand_prefix_map") or ())
        if isinstance(pair, (list, tuple)) and len(pair) == 2
    )
    return MarketChannelLensSpec(
        channel_code=str(raw["channel_code"]),
        display_label=str(raw.get("display_label") or raw["channel_code"]),
        allowed_family_codes=frozenset(str(c) for c in (raw.get("allowed_family_codes") or ("*",))),
        excluded_family_codes=frozenset(str(c) for c in (raw.get("excluded_family_codes") or ())),
        default_packing_spec_code=str(raw.get("default_packing_spec_code") or "STANDARD"),
        default_inspection_plan_code=str(raw.get("default_inspection_plan_code") or "INTERNAL_QAP"),
        default_warranty_months=int(raw.get("default_warranty_months") or 12),
        default_statutory_regime_codes=tuple(
            str(r) for r in (raw.get("default_statutory_regime_codes") or ())
        ),
        partner_rebrand_prefix_map=rebrands,
        is_default_channel=bool(raw.get("is_default_channel", False)),
    )


def _lens_to_dict(ln: MarketChannelLensSpec) -> JsonObject:
    return {
        "channel_code": ln.channel_code,
        "display_label": ln.display_label,
        "allowed_family_codes": sorted(ln.allowed_family_codes),
        "excluded_family_codes": sorted(ln.excluded_family_codes),
        "default_packing_spec_code": ln.default_packing_spec_code,
        "default_inspection_plan_code": ln.default_inspection_plan_code,
        "default_warranty_months": ln.default_warranty_months,
        "default_statutory_regime_codes": list(ln.default_statutory_regime_codes),
        "partner_rebrand_prefix_map": [list(p) for p in ln.partner_rebrand_prefix_map],
        "is_default_channel": ln.is_default_channel,
    }


class TenantGovernanceAndFinOpsUseCase(TenantGovernanceAndFinOpsUseCasePort):
    """Stateless orchestrator for Multi-Tenant Onboarding, Policies, Warm-Ring Rollback & FinOps."""

    def __init__(
        self,
        *,
        governance_repo: TenantGovernanceRepositoryPort,
        bundle_archive: CartridgeBundleArchivePort,
        crucible_runner: ZeroHistoryCrucibleRunnerPort,
        job_wakeup: DirectCatalogJobWakeupPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        retrieval_port: CatalogRetrievalPort | None = None,
        retail_meters_port: PricingRetailMetersPort | None = None,
        cost_actuals_port: CostManagementActualsPort | None = None,
        pack_loader: NormativeStandardsPackPort | None = None,
        autonomy_repo: AutonomyGovernanceRepositoryPort | None = None,
        brake_repo: SupplyCompilationBrakeRepositoryPort | None = None,
        proposal_repo: SupplyGovernanceProposalRepositoryPort | None = None,
        epoch_release_uc: EpochReleaseUseCasePort | None = None,
        catalog_studio_uc: CatalogStudioUseCasePort | None = None,
        safety_standards_uc: SafetyStandardsUseCasePort | None = None,
        rule_graph_port: CPQRuleGraphPort | None = None,
        cross_slice_join_port: CrossSliceJoinLifecycleDrivingPort | None = None,
        normative_pack_release_repo: TenantNormativePackReleaseRepositoryPort | None = None,
        normative_pack_release_compiler: NormativePackReleaseCompilerPort | None = None,
        is_cloud_runtime: bool = False,
        environment_issuer_id: str = "quotation-authority-local",
    ) -> None:
        self._governance_repo = governance_repo
        self._bundle_archive = bundle_archive
        self._crucible_runner = crucible_runner
        self._job_wakeup = job_wakeup
        self._worm = worm_notary
        self._retrieval_port = retrieval_port
        self._retail_meters = retail_meters_port
        self._cost_actuals = cost_actuals_port
        self._pack_loader = pack_loader
        self._autonomy_repo = autonomy_repo
        self._brake_repo = brake_repo
        self._proposal_repo = proposal_repo
        self._epoch_release_uc = epoch_release_uc
        self._catalog_studio_uc = catalog_studio_uc
        self._safety_standards_uc = safety_standards_uc
        self._rule_graph_port = rule_graph_port
        self._cross_slice_join_port = cross_slice_join_port
        self._normative_pack_release_repo = normative_pack_release_repo
        self._normative_pack_release_compiler = normative_pack_release_compiler
        self._forbid_retail_payload_override = bool(is_cloud_runtime)
        self._issuer_id = environment_issuer_id

    def _require_proposal_repo(self) -> SupplyGovernanceProposalRepositoryPort:
        if self._proposal_repo is None:
            raise RuntimeError("SUPPLY_GOVERNANCE_PROPOSAL_REPOSITORY_REQUIRED")
        return self._proposal_repo

    def list_available_vertical_packs(self) -> tuple[JsonObject, ...]:
        """Lists signed `Stratum-beta` vertical normative packs available for tenant binding (`CLAIM-07`)."""
        if not isinstance(self._pack_loader, _AvailableVerticalPacksProvider):
            return ()
        envelopes = self._pack_loader.list_available_vertical_packs()
        out: list[JsonObject] = []
        for env in envelopes:
            out.append(
                {
                    "pack_code": env.vertical_slug,
                    "pack_version": env.pack_semver,
                    "vertical_slug": env.vertical_slug,
                    "pack_semver": env.pack_semver,
                    "display_name": env.vertical_slug.replace("_", " ").title(),
                    "title": env.vertical_slug.replace("_", " ").title(),
                    "jcs_sha256": env.pack_jcs_sha256,
                    "pack_jcs_sha256": env.pack_jcs_sha256,
                    "signer_key_id": env.signer_key_id,
                    "source_layer": "CONTAINER_BASE",
                }
            )
        return tuple(out)

    def _validate_vertical_pack_exists(
        self,
        *,
        pack_code: str,
        pack_version: str,
    ) -> tuple[str, str]:
        code_norm = pack_code.strip().lower()
        ver_norm = (pack_version or "1.0.0").strip()
        if not code_norm:
            raise ValueError("UNKNOWN_VERTICAL_PACK:empty_pack_code")
        if self._pack_loader is not None:
            try:
                self._pack_loader.load_signed_pack_envelope(
                    vertical_slug=code_norm,
                    pack_semver=ver_norm,
                )
            except (FileNotFoundError, LookupError, ValueError) as exc:
                raise ValueError(f"UNKNOWN_VERTICAL_PACK:{code_norm}@{ver_norm}") from exc
        return code_norm, ver_norm

    @staticmethod
    def _extract_pack_code_and_version_from_proposal(
        *,
        target_ref: str,
        payload_json: str,
    ) -> tuple[str, str]:
        raw_payload: Mapping[str, object] = {}
        if payload_json and payload_json.strip():
            parsed = json.loads(payload_json)
            if isinstance(parsed, Mapping):
                raw_payload = parsed
        pack_code = str(raw_payload.get("pack_code") or raw_payload.get("pack") or "").strip()
        pack_ver = str(raw_payload.get("pack_version") or "1.0.0").strip()
        cleaned_ref = target_ref.removeprefix("pack:").strip()
        if "@" in cleaned_ref:
            left_p, right_v = cleaned_ref.split("@", 1)
            if not pack_code:
                pack_code = left_p.strip()
            if right_v.strip() and "pack_version" not in raw_payload:
                pack_ver = right_v.strip()
        elif ":" in cleaned_ref:
            left_p, right_v = cleaned_ref.split(":", 1)
            if not pack_code:
                pack_code = left_p.strip()
            if right_v.strip() and "pack_version" not in raw_payload:
                pack_ver = right_v.strip()
        elif not pack_code:
            pack_code = cleaned_ref
        return pack_code.strip().lower(), (pack_ver or "1.0.0").strip()

    async def _hydrate_warm_ring_from_pg_if_available_async(
        self,
        tenant_id: UUID,
        *,
        profile_override: JsonObject | None = None,
    ) -> list[JsonObject]:
        prof = (
            profile_override
            if profile_override is not None
            else (
                await self._governance_repo.get_tenant_profile(tenant_id)
                if self._governance_repo is not None
                else None
            )
        )
        pg_rows = prof.get("pg_warm_ring_rows") if isinstance(prof, Mapping) else None
        if (
            isinstance(pg_rows, Sequence)
            and not isinstance(pg_rows, (str, bytes))
            and pg_rows
            and isinstance(self._bundle_archive, _WarmRingEpochHydrator)
        ):
            typed_rows = [r for r in pg_rows if isinstance(r, Mapping)]
            if typed_rows:
                return self._bundle_archive.hydrate_warm_ring_from_sealed_epochs(
                    tenant_id, typed_rows
                )
        return list(self._bundle_archive.list_warm_ring_status(tenant_id))

    def _prepare_onboarding_artifacts(
        self,
        *,
        tenant_id: UUID,
        tenant_slug: str,
        display_name: str,
        home_jurisdiction_code: str,
        default_market_channel_code: str,
        corporate_letterhead_title: str,
        families_spec: Sequence[JsonObject] | None,
        lenses_spec: Sequence[MarketChannelLensSpec] | None,
        primary_entra_tid: UUID | None = None,
    ) -> tuple[JsonObject, JsonObject, str | None, bytes]:
        slug_clean = tenant_slug.strip().lower()
        if not slug_clean:
            raise ValueError("tenant_slug must be non-empty.")

        eff_families: Sequence[JsonObject] = tuple(families_spec) if families_spec else ()
        eff_channel_code = (default_market_channel_code or "DOMESTIC_DEFAULT").strip().upper()
        eff_lenses: tuple[MarketChannelLensSpec, ...] = (
            tuple(lenses_spec)
            if lenses_spec
            else (
                MarketChannelLensSpec(
                    channel_code=eff_channel_code,
                    display_label=f"{display_name} Default Channel",
                    allowed_family_codes=frozenset({"*"}),
                    excluded_family_codes=frozenset(),
                    default_packing_spec_code="STANDARD",
                    default_inspection_plan_code="INTERNAL_QAP",
                    default_warranty_months=12,
                    default_statutory_regime_codes=(),
                    partner_rebrand_prefix_map=(),
                    is_default_channel=True,
                ),
            )
        )

        fam_codes = frozenset(str(f["family_id"]).upper() for f in eff_families)
        stat_regimes = frozenset(
            reg for ln in eff_lenses for reg in ln.default_statutory_regime_codes
        )
        c10 = verify_check_c10_market_channel_lens_closure(
            lenses=eff_lenses,
            promoted_family_codes=fam_codes,
            known_statutory_regime_codes=stat_regimes,
        )
        if not c10.passed:
            raise ValueError(f"TENANT_ONBOARD_CHECK_C10_FAILED:{c10}")

        if self._worm is None:
            raise WormNotarySignatureRequiredError("GOVERNANCE_WORM_NOTARY_REQUIRED_FOR_ONBOARDING")
        issuer_id = self._bundle_archive.expected_issuer_id or self._issuer_id

        crucibles: list[ZeroHistoryFamilyCrucibleScorecard] = [
            self._crucible_runner.evaluate_family_crucible(
                tenant_id=tenant_id,
                build_id=tenant_id,
                family_code=fc,
                precedent_case_count=0,
            )
            for fc in sorted(fam_codes)
        ]

        uri: str | None = None
        raw_b = b""
        if eff_families:
            ont_bytes = json.dumps(
                {"families": list(eff_families), "directed_edges": []}, sort_keys=True
            ).encode("utf-8")
            pol_bytes = json.dumps({"tenant_slug": slug_clean}, sort_keys=True).encode("utf-8")
            lex_bytes = json.dumps({"synonyms": []}, sort_keys=True).encode("utf-8")
            split_bytes = json.dumps({"case_partitions": {}}, sort_keys=True).encode("utf-8")
            vec_bytes = b""

            epoch_id = f"EPOCH-{slug_clean.upper()}-E0"
            key_rec, sig_bytes = _sign_seal_envelope_bytes(
                worm_notary=self._worm,
                environment_issuer_id=str(issuer_id),
                tenant_id_str=str(tenant_id),
                cartridge_epoch_id=epoch_id,
                activation_seq=1,
                leaf_ont_sha256=hashlib.sha256(ont_bytes).hexdigest(),
                leaf_policy_sha256=hashlib.sha256(pol_bytes).hexdigest(),
                leaf_workflow_sha256=hashlib.sha256(vec_bytes).hexdigest(),
                leaf_pref_val_sha256=hashlib.sha256(lex_bytes).hexdigest(),
                leaf_crucible_sha256=hashlib.sha256(split_bytes).hexdigest(),
            )
            key_id = key_rec.key_id
            self._bundle_archive.register_notary_key(key_rec, tenant_id=tenant_id)
            sig_doc = json.loads(sig_bytes.decode("utf-8"))
            merkle_root = str(sig_doc["merkle_root_sha256"])
            merkle_seal_bytes = json.dumps(
                {
                    "activation_seq": 1,
                    "cartridge_epoch_id": epoch_id,
                    "committed_wal_lsn": "0/0",
                    "embedding_space_id": "0" * 64,
                    "environment_issuer_id": str(issuer_id),
                    "epoch_merkle_root_sha256": merkle_root,
                    "leaf_c1_ontology_and_lexicon_sha256": str(sig_doc["leaf_ont_sha256"]),
                    "leaf_c2_safety_and_packs_sha256": str(sig_doc["leaf_policy_sha256"]),
                    "leaf_c3_joins_skills_and_vectors_sha256": str(sig_doc["leaf_workflow_sha256"]),
                    "leaf_c4_policies_and_lenses_sha256": str(sig_doc["leaf_pref_val_sha256"]),
                    "leaf_c5_crucible_and_linker_sha256": str(sig_doc["leaf_crucible_sha256"]),
                    "notary_ed25519_sig_hex": str(sig_doc["ed25519_signature_hex"]),
                    "notary_key_id": key_id,
                    "schema_version": "1.0",
                    "source_build_id": str(tenant_id),
                    "tenant_id": str(tenant_id),
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")

            uri, b_sha, raw_b = self._bundle_archive.assemble_and_seal_tar_zst_bundle(
                tenant_id=tenant_id,
                cartridge_epoch_id=epoch_id,
                entries_by_path={
                    "MANIFEST.sig.json": sig_bytes,
                    "merkle_seal.json": merkle_seal_bytes,
                    "families_ontology.json": ont_bytes,
                    "lexical_synonym_graph.json": lex_bytes,
                    "runtime_policies.json": pol_bytes,
                    "evaluation_split_manifest.json": split_bytes,
                    "vectors_fp32.bin": vec_bytes,
                },
            )
            self._bundle_archive.mount_bundle_into_warm_ring(
                tenant_id=tenant_id,
                blob_uri=uri,
                bundle_bytes=raw_b,
                expected_bundle_sha256=b_sha,
            )
        else:
            key_id = str(self._worm.active_key_id)
            pub_hex = str(self._worm.active_public_key_hex)
            self._bundle_archive.register_notary_key(
                NotaryKeyRecord(
                    key_id=key_id,
                    public_key_hex=pub_hex,
                    lifecycle_state=NotaryKeyLifecycleState.ACTIVE,
                    environment_issuer_id=str(issuer_id),
                ),
                tenant_id=tenant_id,
            )
            epoch_id = "AWAITING-FIRST-SEAL"
            merkle_root = "0" * 64

        letterhead = (
            corporate_letterhead_title.strip()
            if corporate_letterhead_title.strip()
            else f"{display_name} — Technical Quotation Desk"
        )
        bootstrap_prof = TenantBootstrapProfile(
            tenant_id=str(tenant_id),
            tenant_slug=slug_clean,
            display_name=display_name,
            home_jurisdiction_code=home_jurisdiction_code,
            default_market_channel_code=eff_lenses[0].channel_code,
            corporate_letterhead_title=letterhead,
            active_notary_key_id=key_id,
        )
        canary_rec = build_canary_causal_vault_receipt(
            baseline_epoch_sha256="0" * 64,
            candidate_epoch_sha256=merkle_root,
            dev55_traces=(),
            holdout30_Internal_traces_masked=(),
            holdout30_raw_score_delta_bps=0,
        )
        profile_payload: dict[str, object] = {
            "tenant_id": bootstrap_prof.tenant_id,
            "tenant_slug": bootstrap_prof.tenant_slug,
            "display_name": bootstrap_prof.display_name,
            "home_jurisdiction_code": bootstrap_prof.home_jurisdiction_code,
            "default_market_channel_code": bootstrap_prof.default_market_channel_code,
            "corporate_letterhead_title": bootstrap_prof.corporate_letterhead_title,
            "active_notary_key_id": bootstrap_prof.active_notary_key_id,
            "promoted_families": sorted(fam_codes),
            "statutory_regimes": sorted(stat_regimes),
            "market_channel_lenses": [_lens_to_dict(ln) for ln in eff_lenses],
            "zero_history_crucibles": [
                {
                    "family_code": sc.family_code,
                    "precedent_case_count": sc.precedent_case_count,
                    "disposition": sc.disposition.value,
                    "s1_nominal_passed": sc.s1_nominal_passed,
                    "s2_boundary_passed": sc.s2_boundary_passed,
                    "s3_safety_veto_passed": sc.s3_safety_veto_passed,
                    "s4_humility_abstain_passed": sc.s4_humility_abstain_passed,
                    "isa20_dry_render_passed": sc.isa20_dry_render_passed,
                    "synthetic_self_generated": sc.synthetic_self_generated,
                    "sample_cards": [
                        {
                            "probe_id": c.probe_id,
                            "stratum": c.stratum.value,
                            "synthetic_buyer_prompt": c.synthetic_buyer_prompt,
                            "expected_outcome_code": c.expected_outcome_code,
                            "actual_outcome_code": c.actual_outcome_code,
                            "passed": c.passed,
                        }
                        for c in sc.sample_cards
                    ],
                }
                for sc in crucibles
            ],
            "canary_causal_receipt": {
                "baseline_epoch_sha256": canary_rec.baseline_epoch_sha256,
                "candidate_epoch_sha256": canary_rec.candidate_epoch_sha256,
                "dev55_benign_equivalent_count": canary_rec.dev55_benign_equivalent_count,
                "dev55_explained_count": canary_rec.dev55_explained_count,
                "dev55_unexplained_regression_count": canary_rec.dev55_unexplained_regression_count,
                "holdout30_explained_count": canary_rec.holdout30_explained_count,
                "holdout30_unexplained_regression_count": canary_rec.holdout30_unexplained_regression_count,
                "holdout30_safety_violation_count": canary_rec.holdout30_safety_violation_count,
                "holdout30_raw_score_delta_bps": canary_rec.holdout30_raw_score_delta_bps,
                "promotion_eligible_standard": canary_rec.promotion_eligible_standard,
                "requires_dual_lane2_spec_evolution_override": (
                    canary_rec.requires_dual_lane2_spec_evolution_override
                ),
            },
        }
        if primary_entra_tid is not None:
            profile_payload["primary_entra_tid"] = str(primary_entra_tid)
        summary_out: JsonObject = {
            "tenant_id": str(tenant_id),
            "tenant_slug": slug_clean,
            "display_name": display_name,
            "cartridge_epoch_id": epoch_id,
            "merkle_root_sha256": merkle_root,
            "promoted_families": sorted(fam_codes),
            "crucibles_all_passed": all(
                sc.disposition.value == "PROMOTE_ELIGIBLE" for sc in crucibles
            ),
            "check_c10_passed": c10.passed,
        }
        return profile_payload, summary_out, uri, raw_b  # type: ignore[return-value]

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
    ) -> JsonObject:
        if isinstance(self._governance_repo, SyncTenantOnboardingCachePort):
            if self._governance_repo.has_tenant_initialized_sync(tenant_id, tenant_slug.strip().lower()):
                raise ValueError(
                    f"TENANT_ALREADY_INITIALIZED: tenant '{tenant_id}' / '{tenant_slug}' is already initialized."
                )
        if self._bundle_archive.list_warm_ring_status(tenant_id):
            raise ValueError(
                f"TENANT_ALREADY_INITIALIZED: tenant '{tenant_id}' already has mounted warm-ring epochs."
            )

        profile_payload, summary_out, _uri, _raw_b = self._prepare_onboarding_artifacts(
            tenant_id=tenant_id,
            tenant_slug=tenant_slug,
            display_name=display_name,
            home_jurisdiction_code=home_jurisdiction_code,
            default_market_channel_code=default_market_channel_code,
            corporate_letterhead_title=corporate_letterhead_title,
            families_spec=families_spec,
            lenses_spec=lenses_spec,
        )
        if isinstance(self._governance_repo, SyncTenantOnboardingCachePort):
            self._governance_repo.cache_tenant_onboarding_sync(tenant_id, profile_payload)
        return summary_out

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
        actor_oid: UUID | None = None,
        primary_entra_tid: UUID | None = None,
    ) -> JsonObject:
        existing = await self._governance_repo.get_tenant_profile(tenant_id)
        if existing is not None:
            raise ValueError(
                f"TENANT_ALREADY_INITIALIZED: tenant '{tenant_id}' is already initialized; re-onboarding wipe forbidden."
            )
        profile_payload, summary_out, bundle_uri, bundle_bytes = self._prepare_onboarding_artifacts(
            tenant_id=tenant_id,
            tenant_slug=tenant_slug,
            display_name=display_name,
            home_jurisdiction_code=home_jurisdiction_code,
            default_market_channel_code=default_market_channel_code,
            corporate_letterhead_title=corporate_letterhead_title,
            families_spec=families_spec,
            lenses_spec=lenses_spec,
            primary_entra_tid=primary_entra_tid,
        )
        mutable_payload = dict(profile_payload)
        if bundle_uri is not None and bundle_bytes:
            persisted_uri = await self._bundle_archive.persist_worm_bundle_to_blob_vault_async(
                tenant_id=tenant_id,
                blob_uri=bundle_uri,
                bundle_bytes=bundle_bytes,
            )
            mutable_payload["worm_bundle_blob_uri"] = persisted_uri
        await self._governance_repo.persist_tenant_onboarding(
            tenant_id,
            tenant_slug=str(mutable_payload["tenant_slug"]),
            display_name=display_name,
            home_jurisdiction_code=home_jurisdiction_code,
            default_market_channel_code=str(mutable_payload["default_market_channel_code"]),
            corporate_letterhead_title=str(mutable_payload["corporate_letterhead_title"]),
            profile_payload=mutable_payload,  # type: ignore[arg-type]
            actor_oid=actor_oid,
        )
        return summary_out

    async def get_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        profile = await self._governance_repo.get_tenant_profile(tenant_id)
        if profile is None:
            raise LookupError("TENANT_NOT_ONBOARDED")

        raw_lenses = profile.get("pg_market_channel_lenses") or profile.get("market_channel_lenses") or ()
        lenses = tuple(
            _lens_from_dict(ln)
            for ln in raw_lenses  # type: ignore[union-attr]
            if isinstance(ln, Mapping)
        )
        if not lenses:
            def_ch = str(profile.get("default_market_channel_code") or "DOMESTIC_DEFAULT").strip().upper()
            lenses = (
                MarketChannelLensSpec(
                    channel_code=def_ch,
                    display_label=f"{profile.get('display_name') or 'Tenant'} Default Channel",
                    allowed_family_codes=frozenset({"*"}),
                    excluded_family_codes=frozenset(),
                    default_packing_spec_code="STANDARD",
                    default_inspection_plan_code="INTERNAL_QAP",
                    default_warranty_months=12,
                    default_statutory_regime_codes=(),
                    partner_rebrand_prefix_map=(),
                    is_default_channel=True,
                ),
            )
        promoted_fams = frozenset(
            str(f).upper() for f in (profile.get("promoted_families") or ())  # type: ignore[union-attr]
        )
        stat_regimes = frozenset(
            str(r)
            for r in (
                profile.get("statutory_regimes")
                or tuple(reg for ln in lenses for reg in ln.default_statutory_regime_codes)
            )  # type: ignore[union-attr]
        ) | frozenset(reg for ln in lenses for reg in ln.default_statutory_regime_codes)
        c10 = verify_check_c10_market_channel_lens_closure(
            lenses=lenses,
            promoted_family_codes=promoted_fams,
            known_statutory_regime_codes=stat_regimes,
        )

        mh = self._bundle_archive.get_tenant_mount_health(tenant_id)
        mount_dto: JsonObject = {
            "state": mh.health_state.value,
            "quote_plane_http_status": mh.quote_plane_http_status,
            "recovery_plane_http_status": mh.recovery_plane_http_status,
            "failure_code": mh.failure_code,
        }

        issuer_id = self._bundle_archive.expected_issuer_id or self._issuer_id
        pg_keys = profile.get("notary_keyring_rows")
        keyring_rows: list[JsonObject] = []
        if isinstance(pg_keys, Sequence) and not isinstance(pg_keys, (str, bytes)) and pg_keys:
            for kr in pg_keys:
                if not isinstance(kr, Mapping):
                    continue
                k_id = str(kr.get("key_id") or "").strip()
                pub_hex = str(kr.get("public_key_hex") or "").strip().lower()
                lc_raw = str(kr.get("lifecycle_state") or "ACTIVE").strip().upper()
                if not k_id or not pub_hex:
                    continue
                lc_enum = (
                    NotaryKeyLifecycleState(lc_raw)
                    if lc_raw in {m.value for m in NotaryKeyLifecycleState}
                    else NotaryKeyLifecycleState.ACTIVE
                )
                self._bundle_archive.register_notary_key(
                    NotaryKeyRecord(
                        key_id=k_id,
                        public_key_hex=pub_hex,
                        lifecycle_state=lc_enum,
                        environment_issuer_id=str(issuer_id),
                    ),
                    tenant_id=tenant_id,
                )
                keyring_rows.append(
                    {
                        "key_id": k_id,
                        "lifecycle_state": lc_enum.value,
                        "environment_issuer_id": str(issuer_id),
                        "public_key_prefix": pub_hex[:16],
                    }
                )
        else:
            if self._worm is not None and self._worm.active_key_id and self._worm.active_public_key_hex:
                existing_ids = {k.key_id for k in self._bundle_archive.list_keyring(tenant_id)}
                if self._worm.active_key_id not in existing_ids:
                    self._bundle_archive.register_notary_key(
                        NotaryKeyRecord(
                            key_id=self._worm.active_key_id,
                            public_key_hex=self._worm.active_public_key_hex,
                            lifecycle_state=NotaryKeyLifecycleState.ACTIVE,
                            environment_issuer_id=str(issuer_id),
                        ),
                        tenant_id=tenant_id,
                    )
            raw_keys = self._bundle_archive.list_keyring(tenant_id)
            if (
                self._worm is not None
                and self._worm.active_key_id
                and self._worm.active_key_id != "notary-ed25519-k1-active"
            ):
                raw_keys = tuple(
                    sorted(
                        (
                            k
                            for k in raw_keys
                            if k.key_id != "notary-ed25519-k1-active"
                            or k.lifecycle_state is not NotaryKeyLifecycleState.ACTIVE
                        ),
                        key=lambda x: (0 if x.key_id == self._worm.active_key_id else 1, x.key_id),  # type: ignore[union-attr]
                    )
                )
            keyring_rows = [
                {
                    "key_id": k.key_id,
                    "lifecycle_state": k.lifecycle_state.value,
                    "environment_issuer_id": k.environment_issuer_id,
                    "public_key_prefix": k.public_key_hex[:16],
                }
                for k in raw_keys
            ]

        warm_ring = await self._hydrate_warm_ring_from_pg_if_available_async(
            tenant_id,
            profile_override=profile,
        )

        fin_raw = await self._governance_repo.get_finops_budget_state(tenant_id)
        fin = {
            "monthly_ceiling_micro_inr": int(
                fin_raw.get("monthly_ceiling_micro_inr") or DEFAULT_MONTHLY_CEILING_MICRO_INR
            ),
            "daily_soft_cap_micro_inr": int(
                fin_raw.get("daily_soft_cap_micro_inr") or SUPPLY_DAILY_SOFT_CAP_MICRO_INR
            ),
            "per_batch_cap_micro_inr": int(
                fin_raw.get("per_batch_cap_micro_inr") or SUPPLY_PER_BATCH_CAP_MICRO_INR
            ),
            "lane3_reserve_micro_inr": int(
                fin_raw.get("lane3_reserve_micro_inr") or DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR
            ),
            "mtd_settled_spend_micro_inr": int(fin_raw.get("mtd_settled_spend_micro_inr") or 0),
            "daily_settled_spend_micro_inr": int(fin_raw.get("daily_settled_spend_micro_inr") or 0),
        }
        fin_gate = evaluate_supply_finops_gate(
            mtd_settled_spend_micro_inr=fin["mtd_settled_spend_micro_inr"],
            daily_settled_spend_micro_inr=fin["daily_settled_spend_micro_inr"],
            estimated_batch_cost_micro_inr=0,
            monthly_ceiling_micro_inr=fin["monthly_ceiling_micro_inr"],
            daily_soft_cap_micro_inr=fin["daily_soft_cap_micro_inr"],
            per_batch_cap_micro_inr=fin["per_batch_cap_micro_inr"],
            lane3_emergency_reserve_micro_inr=fin["lane3_reserve_micro_inr"],
        )

        latest_build = profile.get("latest_compilation_build")
        if isinstance(latest_build, Mapping):
            wall_secs = max(0, int(str(latest_build.get("total_wall_seconds") or 0)))
            pause_secs = max(0, min(wall_secs, int(str(latest_build.get("human_pause_seconds") or 0))))
            b_state = str(latest_build.get("build_state") or "")
            rem_secs = 0 if b_state in ("CANDIDATE_FROZEN", "PROMOTED_SEALED", "SUPERSEDED_ARCHIVED") else 60
            sla = evaluate_stop_clock_sla(
                tier=SupplyTurnaroundTier.TIER_INCREMENTAL_BROCHURE_10M,
                total_wall_seconds=wall_secs,
                human_pause_seconds=pause_secs,
                currently_waiting_on_human=False,
                estimated_remaining_work_seconds=rem_secs,
            )
            turnaround_sla_dto: JsonObject = {
                "tier": sla.tier.value,
                "total_wall_seconds": sla.total_wall_seconds,
                "human_pause_seconds": sla.human_pause_seconds,
                "active_machine_seconds": sla.active_machine_seconds,
                "sla_target_seconds": sla.sla_target_seconds,
                "eta_remaining_seconds": sla.eta_remaining_seconds,
                "compliance_state": sla.compliance_state.value,
            }
        else:
            turnaround_sla_dto = {
                "tier": SupplyTurnaroundTier.TIER_INCREMENTAL_BROCHURE_10M.value,
                "total_wall_seconds": None,
                "human_pause_seconds": None,
                "active_machine_seconds": None,
                "sla_target_seconds": 600,
                "eta_remaining_seconds": 0,
                "compliance_state": "NO_BUILDS_RECORDED",
            }

        raw_policies = await self._governance_repo.list_band_b_policies(tenant_id)
        validated_pols: list[ValidatedBandBPolicyRecord] = []
        valid_domain_values = {d.value for d in BandBPolicyDomainCanonical}
        for rp in raw_policies:
            dom_str = str(rp.get("policy_domain") or "").strip().upper()
            if dom_str not in valid_domain_values:
                continue
            try:
                validated_pols.append(
                    validate_and_seal_band_b_policy(
                        tenant_id=str(tenant_id),
                        policy_domain=BandBPolicyDomainCanonical(dom_str),
                        policy_payload=dict(rp.get("policy_payload") or {}),  # type: ignore[arg-type]
                        market_profile_scope=str(rp.get("market_profile_scope") or "ALL_MARKETS"),
                        policy_revision=int(rp.get("policy_revision") or 1),
                    )
                )
            except (KeyError, ValueError):
                continue

        playbooks = await self._governance_repo.list_skill_playbooks(tenant_id)
        c11 = verify_check_c11_hoare_skill_subtyping_closure(
            playbooks,
            known_family_codes=promoted_fams,
        )
        formulas = await self._governance_repo.list_formula_expressions(tenant_id)
        recall_quotes = await self._governance_repo.list_open_validity_quotes_for_recall(
            tenant_id,
            evaluation_date=datetime.now(timezone.utc).date(),
        )
        ocr_mtd_micro = int(fin_raw.get("azure_di_ocr_mtd_micro_inr") or 0)
        ocr_sub_cap_micro = int(
            fin_raw.get("azure_di_ocr_sub_cap_micro_inr")
            or min(fin["monthly_ceiling_micro_inr"], 7_500_000_000)
        )
        roster_total = int(str(profile.get("engineer_routing_roster_count") or 0))
        roster_avail = int(str(profile.get("engineer_routing_roster_available_count") or 0))

        avail_packs: list[JsonObject] = list(self.list_available_vertical_packs())
        seen_pack_pairs: set[tuple[str, str]] = {
            (str(p.get("vertical_slug") or ""), str(p.get("pack_semver") or ""))
            for p in avail_packs
        }
        candidate_pack_diff: JsonObject | None = None
        if self._normative_pack_release_repo is not None:
            tenant_releases = (
                await self._normative_pack_release_repo.list_tenant_sealed_pack_releases_ro_async(
                    tenant_id=tenant_id
                )
            )
            for rel in tenant_releases:
                pair = (rel.vertical_slug, rel.pack_semver)
                if pair in seen_pack_pairs:
                    avail_packs = [
                        p
                        for p in avail_packs
                        if not (
                            str(p.get("vertical_slug") or "") == rel.vertical_slug
                            and str(p.get("pack_semver") or "") == rel.pack_semver
                        )
                    ]
                seen_pack_pairs.add(pair)
                avail_packs.append(
                    {
                        "pack_code": rel.vertical_slug,
                        "pack_version": rel.pack_semver,
                        "vertical_slug": rel.vertical_slug,
                        "pack_semver": rel.pack_semver,
                        "display_name": rel.vertical_slug.replace("_", " ").title(),
                        "title": rel.vertical_slug.replace("_", " ").title(),
                        "jcs_sha256": rel.pack_jcs_sha256,
                        "pack_jcs_sha256": rel.pack_jcs_sha256,
                        "signer_key_id": rel.signer_key_id,
                        "source_layer": "TENANT_WORM_RELEASE",
                    }
                )
            if self._pack_loader is not None:
                chiral_kid = (
                    self._normative_pack_release_compiler.signer_key_id
                    if self._normative_pack_release_compiler is not None
                    else ""
                )
                candidate_pack_diff = await compute_candidate_pack_diff_for_tenant_async(
                    tenant_id=tenant_id,
                    release_repo=self._normative_pack_release_repo,
                    pack_port=self._pack_loader,
                    chiral_signing_key_id=chiral_kid,
                )
        raw_dist_gov = profile.get("distillation_governance")
        dist_gov_map = raw_dist_gov if isinstance(raw_dist_gov, Mapping) else {}

        return {
            "tenant_profile": {
                "tenant_id": str(profile.get("tenant_id") or tenant_id),
                "tenant_slug": str(profile.get("tenant_slug") or ""),
                "display_name": str(profile.get("display_name") or ""),
                "default_market_channel_code": str(
                    profile.get("default_market_channel_code") or "DOMESTIC_DEFAULT"
                ),
            },
            "mount_health": mount_dto,
            "keyring": keyring_rows,
            "warm_ring": warm_ring,
            "available_vertical_packs": avail_packs,
            "distillation_governance": {
                "allow_anonymized_k3_distillation": bool(
                    dist_gov_map.get("allow_anonymized_k3_distillation", False)
                ),
                "is_nda_partner": bool(dist_gov_map.get("is_nda_partner", False)),
                "candidate_pack_diff": candidate_pack_diff,
            },
            "two_key_peer_signers": list(profile.get("two_key_peer_signers") or ()),  # type: ignore[arg-type]
            "engineer_routing_roster_count": roster_total,
            "engineer_routing_roster_available_count": roster_avail,
            "gate3_engineer_roster_ready": roster_avail > 0,
            "pending_rollback_proposal": profile.get("pending_rollback_proposal"),
            "canary_causal_receipt": profile.get("canary_causal_receipt")
            or {
                "baseline_epoch_sha256": "",
                "candidate_epoch_sha256": "",
                "dev55_benign_equivalent_count": 0,
                "dev55_explained_count": 0,
                "dev55_unexplained_regression_count": 0,
                "holdout30_explained_count": 0,
                "holdout30_unexplained_regression_count": 0,
                "holdout30_safety_violation_count": 0,
                "holdout30_raw_score_delta_bps": 0,
                "promotion_eligible_standard": False,
                "requires_dual_lane2_spec_evolution_override": False,
            },
            "zero_history_crucibles": list(profile.get("zero_history_crucibles") or ()),  # type: ignore[arg-type]
            "market_channel_lenses": [_lens_to_dict(ln) for ln in lenses],
            "check_c10_market_lens_closure": {
                "passed": c10.passed,
                "default_channel_count": c10.default_channel_count,
                "unknown_family_refs": list(c10.unknown_family_refs),
            },
            "finops_envelopes": dict(fin)
            | {
                "band": fin_gate.band.value,
                "max_worker_concurrency": fin_gate.max_worker_concurrency,
                "remaining_standard_monthly_micro_inr": fin_gate.remaining_standard_monthly_micro_inr,
                "quote_plane_unaffected": fin_gate.quote_plane_unaffected,
            },
            "supply_batch_finops": {
                "supply_batch_mtd_micro_inr": fin["mtd_settled_spend_micro_inr"],
                "supply_batch_cap_micro_inr": fin["monthly_ceiling_micro_inr"],
                "daily_settled_spend_micro_inr": fin["daily_settled_spend_micro_inr"],
                "daily_soft_cap_micro_inr": fin["daily_soft_cap_micro_inr"],
                "per_batch_cap_micro_inr": fin["per_batch_cap_micro_inr"],
                "lane3_reserve_micro_inr": fin["lane3_reserve_micro_inr"],
                "azure_di_ocr_mtd_micro_inr": ocr_mtd_micro,
                "azure_di_ocr_sub_cap_micro_inr": ocr_sub_cap_micro,
                "band": fin_gate.band.value,
                "max_worker_concurrency": fin_gate.max_worker_concurrency,
            },
            "turnaround_sla": turnaround_sla_dto,
            "recall_radar_open_quotes": list(recall_quotes),
            "band_b_policy_plane": {
                "domain_count": len(validated_pols),
                "leaf_policy_sha256": compute_leaf_policy_bundle_sha256(tuple(validated_pols)),
                "policies": [
                    {
                        "policy_domain": r.policy_domain.value,
                        "market_profile_scope": r.market_profile_scope,
                        "policy_revision": r.policy_revision,
                        "policy_sha256": r.policy_sha256,
                    }
                    for r in validated_pols
                ],
            },
            "skill_playbooks_c11": {
                "passed": c11.passed,
                "c5_skill_subtyping_closed": c11.c5_skill_subtyping_closed,
                "verified_playbook_count": c11.verified_playbook_count,
                "total_reference_slice_count": c11.total_reference_slice_count,
                "leaf_skills_sha256": c11.leaf_skills_sha256,
                "playbooks": [
                    {
                        "skill_slug": p.skill_slug,
                        "display_title": p.display_title,
                        "target_guild_cell": p.target_guild_cell,
                        "header_manifest_tokens": p.header_manifest_tokens,
                        "body_procedure_tokens": p.body_procedure_tokens,
                        "stage1_manifest_tokens": p.header_manifest_tokens,
                        "stage2_sop_tokens": p.body_procedure_tokens,
                        "max_reasoning_cycles": p.max_reasoning_cycles,
                    }
                    for p in sorted(playbooks, key=lambda x: x.skill_slug)
                ],
            },
            "verified_formulas": list(formulas),
            "operator_synthesis_handoffs": list(
                profile.get("operator_synthesis_handoffs") or ()  # type: ignore[arg-type]
            ),
        }

    async def upsert_band_b_tenant_policy(
        self,
        *,
        tenant_id: UUID,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload: JsonObject,
        actor_oid: UUID | None = None,
        actor_display_name: str = "Catalog Steward",
    ) -> JsonObject:
        dom = BandBPolicyDomainCanonical(policy_domain.strip().upper())
        scope_u = (market_profile_scope or "ALL_MARKETS").strip().upper() or "ALL_MARKETS"
        existing = await self._governance_repo.list_band_b_policies(tenant_id)
        prev = next(
            (
                p
                for p in existing
                if str(p.get("policy_domain")) == dom.value
                and str(p.get("market_profile_scope")) == scope_u
            ),
            None,
        )
        next_rev = (int(prev["policy_revision"]) + 1) if prev and prev.get("policy_revision") else 1
        prev_payload = dict(prev["policy_payload"]) if prev and isinstance(prev.get("policy_payload"), Mapping) else None
        validated = validate_and_seal_band_b_policy(
            tenant_id=str(tenant_id),
            policy_domain=dom,
            policy_payload=policy_payload,
            market_profile_scope=scope_u,
            policy_revision=next_rev,
            previous_payload=prev_payload,
        )
        await self._governance_repo.upsert_band_b_policy(
            tenant_id,
            policy_domain=dom.value,
            market_profile_scope=scope_u,
            policy_payload=dict(validated.policy_payload),
            actor_oid=actor_oid,
            actor_display_name=actor_display_name,
        )
        all_after = await self._governance_repo.list_band_b_policies(tenant_id)
        recs = [
            validate_and_seal_band_b_policy(
                tenant_id=str(tenant_id),
                policy_domain=BandBPolicyDomainCanonical(str(p["policy_domain"])),
                policy_payload=dict(p.get("policy_payload") or {}),  # type: ignore[arg-type]
                market_profile_scope=str(p.get("market_profile_scope") or "ALL_MARKETS"),
                policy_revision=int(p.get("policy_revision") or 1),
            )
            for p in all_after
            if p.get("policy_domain")
        ]
        return {
            "record": validated.to_dict(),
            "leaf_policy_sha256": compute_leaf_policy_bundle_sha256(tuple(recs)),
        }

    upsert_band_b_policy = upsert_band_b_tenant_policy

    async def upsert_scenario_skill_playbook(
        self,
        *,
        tenant_id: UUID,
        playbook: ContractedSkillPlaybook,
        actor_oid: UUID | None = None,
    ) -> JsonObject:
        existing = await self._governance_repo.list_skill_playbooks(tenant_id)
        by_slug = {p.skill_slug: p for p in existing}
        by_slug[playbook.skill_slug] = playbook
        prof = await self._governance_repo.get_tenant_profile(tenant_id)
        known_fams = frozenset(
            str(f).upper()
            for f in ((prof or {}).get("promoted_families") or ())  # type: ignore[union-attr]
        )
        c11 = verify_check_c11_hoare_skill_subtyping_closure(
            tuple(by_slug.values()),
            known_family_codes=known_fams,
        )
        if not c11.passed:
            raise ValueError(f"CHECK_C11_HOARE_SKILL_FAILED:{';'.join(c11.diagnostics)}")
        await self._governance_repo.upsert_skill_playbook(
            tenant_id,
            playbook=playbook,
            actor_oid=actor_oid,
        )
        return {
            "playbook": playbook.to_dict(),
            "check_c11": c11.to_dict(),
        }

    upsert_skill_playbook = upsert_scenario_skill_playbook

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
    ) -> JsonObject:
        if not witness_verified_by_human:
            raise ValueError("WITNESS_CONFIRMATION_REQUIRED: witness_verified_by_human must be True.")
        try:
            root_node = parse_formula_ast_node(root_dict)
        except UnregisteredTranscendentalOperatorError as esc:
            handoff = build_third_order_operator_synthesis_handoff(
                family_code=family_code,
                requested_operator_token=esc.requested_operator,
                source_equation_excerpt=source_equation_excerpt or json.dumps(dict(root_dict)),
                provenance_anchor_id=provenance_anchor_id,
            )
            await self._governance_repo.upsert_formula_expression(
                tenant_id,
                family_code=family_code.strip().upper(),
                formula_code=formula_code.strip().upper(),
                payload={"status": "ESCALATED_TO_3RD_ORDER_ADLC_PR", "handoff": handoff.to_dict()},
                actor_oid=actor_oid,
            )
            return {
                "status": "ESCALATED_TO_3RD_ORDER_ADLC_PR",
                "handoff": handoff.to_dict(),
            }

        if len(output_si_exponents) != 5:
            raise ValueError("output_si_exponents must have 5 integer exponents.")
        var_specs = tuple(
            FormulaInputVariableSpec(
                var_key=str(v["var_key"]),
                unit_symbol=str(v.get("unit_symbol") or ""),
                si_exponents=DimensionalExponentVector(
                    *(int(x) for x in (v.get("si_exponents") or [0, 0, 0, 0, 0]))  # type: ignore[union-attr]
                ),
                min_domain_value=Decimal(str(v["min_domain_value"])),
                max_domain_value=Decimal(str(v["max_domain_value"])),
            )
            for v in variables
        )
        spec = FormulaExpressionSpec(
            family_code=family_code.strip().upper(),
            formula_code=formula_code.strip().upper(),
            display_label=display_label.strip(),
            output_var_key=output_var_key.strip(),
            output_unit_symbol=output_unit_symbol.strip(),
            output_si_exponents=DimensionalExponentVector(*(int(x) for x in output_si_exponents)),
            variables=var_specs,
            root=root_node,
            provenance_anchor_id=provenance_anchor_id.strip(),
        )
        witnesses = synthesize_formula_four_point_witnesses(spec)
        payload: JsonObject = {
            "status": "VERIFIED_AND_REGISTERED",
            "family_code": spec.family_code,
            "formula_code": spec.formula_code,
            "display_label": spec.display_label,
            "output_var_key": spec.output_var_key,
            "output_unit_symbol": spec.output_unit_symbol,
            "ast_depth": spec.root.depth(),
            "formula_sha256": spec.formula_sha256,
            "witness_count": len(witnesses),
            "formula": spec.to_dict(),
            "witnesses": [w.to_dict() for w in witnesses],
        }
        await self._governance_repo.upsert_formula_expression(
            tenant_id,
            family_code=spec.family_code,
            formula_code=spec.formula_code,
            payload=payload,
            actor_oid=actor_oid,
        )
        return {
            "status": "VERIFIED_AND_REGISTERED",
            "formula": spec.to_dict(),
            "witnesses": [w.to_dict() for w in witnesses],
        }

    register_formula_expression = register_or_escalate_formula_expression

    def list_open_validity_recall_radar_quotes(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date | None = None,
    ) -> list[JsonObject]:
        eff_date = evaluation_date or datetime.now(timezone.utc).date()
        raw_quotes: Sequence[Mapping[str, object]] = (
            self._governance_repo.list_open_validity_quotes_sync(tenant_id)
            if isinstance(self._governance_repo, SyncRecallRadarPort)
            else ()
        )
        recalled = (
            set(self._governance_repo.get_recalled_families_sync(tenant_id))
            if isinstance(self._governance_repo, SyncRecallRadarPort)
            else set()
        )
        out: list[JsonObject] = []
        for q in raw_quotes:
            in_win = is_issued_s8_quote_in_recall_radar_window(
                issued_date=date.fromisoformat(str(q["issued_date"])),
                valid_until_date=date.fromisoformat(str(q["valid_until_date"])) if q.get("valid_until_date") else None,
                evaluation_date=eff_date,
                already_converted_to_s10_po=bool(q.get("converted_to_s10_po", False)),
            )
            if in_win:
                raw_fams = q.get("families")
                fams = [str(f).upper() for f in raw_fams] if isinstance(raw_fams, Sequence) and not isinstance(raw_fams, (str, bytes)) else []
                row_dict: JsonObject = {str(k): v for k, v in q.items()}  # type: ignore[misc]
                row_dict["impacted_by_active_recall"] = any(f in recalled for f in fams)
                out.append(row_dict)
        return out

    async def list_open_validity_recall_radar_quotes_async(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date | None = None,
    ) -> tuple[OpenValidityRecallQuoteDto, ...]:
        eff_date = evaluation_date or datetime.now(timezone.utc).date()
        return await self._governance_repo.list_open_validity_recall_quotes_async(
            tenant_id,
            evaluation_date=eff_date,
        )

    def assert_quote_plane_mount_healthy(
        self,
        tenant_id: UUID,
    ) -> None:
        mh = self._bundle_archive.get_tenant_mount_health(tenant_id)
        if mh.health_state != CartridgeMountHealthState.MOUNT_VERIFIED_HEALTHY:
            raise RuntimeError(f"QUOTE_PLANE_503_TAMPER_LOCK:{mh.failure_code}")

    def trigger_safety_recall_on_family(
        self,
        tenant_id: UUID,
        family_code: str,
        bad_epoch_id: str | None = None,
    ) -> None:
        if isinstance(self._governance_repo, SyncRecallRadarPort):
            self._governance_repo.record_family_safety_recall_sync(
                tenant_id, family_code.strip().upper(), bad_epoch_id
            )
        if bad_epoch_id:
            self._bundle_archive.mark_epoch_safety_recalled(tenant_id, bad_epoch_id)

    def transition_notary_key_state(
        self,
        *,
        key_id: str,
        new_state: NotaryKeyLifecycleState,
    ) -> None:
        self._bundle_archive.transition_notary_key_state(key_id, new_state.value)

    async def transition_notary_key_state_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        key_id: str,
        new_state: str,
        rationale: str,
    ) -> tuple[str, str]:
        if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Notary key state transition requires <= 900s OIDC authentication."
            )
        normalized_state = NotaryKeyLifecycleState(new_state.strip().upper())
        updated = await self._bundle_archive.transition_notary_key_state_async(
            key_id,
            normalized_state.value,
            tenant_id=principal.tenant_id,
        )
        if self._governance_repo is not None:
            await self._governance_repo.persist_notary_key_lifecycle_state_async(
                principal.tenant_id,
                key_id=updated.key_id,
                public_key_hex=updated.public_key_hex,
                lifecycle_state=updated.lifecycle_state.value,
            )
        wal_lsn = "0/0"
        if self._worm is not None:
            pin_payload: JsonObject = {
                "action": "TRANSITION_NOTARY_KEY_STATE",
                "key_id": updated.key_id,
                "new_state": updated.lifecycle_state.value,
                "rationale": rationale,
                "tenant_id": str(principal.tenant_id),
            }
            payload_sha = hashlib.sha256(canonicalize_jcs_bytes(pin_payload)).hexdigest()
            receipt = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_mode.value,
                    reason_code="NOTARY_KEY_LIFECYCLE_TRANSITION",
                    decision_payload=pin_payload,
                )
            )
            wal_lsn = f"0/{receipt.seq_id:X}"
        return updated.key_id, wal_lsn

    async def execute_governed_warm_ring_rollback(
        self,
        principal: AuthenticatedPrincipal,
        *,
        target_epoch_id: str,
        emergency_safety_brake: bool = False,
        lane2_action: str = "AUTO",
    ) -> tuple[int, JsonObject]:
        tenant_id = principal.tenant_id
        ring_list: list[Mapping[str, object]] = list(
            await self._hydrate_warm_ring_from_pg_if_available_async(tenant_id)
        )
        target_entry = next(
            (r for r in ring_list if str(r.get("cartridge_epoch_id")) == target_epoch_id),
            None,
        )
        if target_entry is None:
            raise KeyError(f"Unknown warm epoch '{target_epoch_id}'.")

        cur_max = max((int(str(r.get("activation_seq") or 0)) for r in ring_list), default=0)
        active_entry = next((r for r in ring_list if bool(r.get("is_active"))), None)
        pre_check = evaluate_rollback_eligibility_and_lane(
            current_max_activation_seq=cur_max,
            target_bank=WarmEpochBankDescriptor(
                cartridge_epoch_id=str(target_entry["cartridge_epoch_id"]),
                epoch_sha256=str(target_entry.get("epoch_sha256") or ""),
                latest_activation_seq=int(str(target_entry.get("activation_seq") or 1)),
                has_active_safety_recall=bool(target_entry.get("has_active_safety_recall", False)),
                open_quote_draft_refcount=int(str(target_entry.get("open_quote_draft_refcount") or 0)),
                partition_attached=bool(target_entry.get("partition_attached", True)),
            ),
            emergency_safety_brake=emergency_safety_brake,
            current_epoch_had_safety_tightening=bool(
                active_entry and active_entry.get("had_safety_tightening", False)
            ),
            current_epoch_had_safety_widening=bool(
                active_entry and active_entry.get("had_safety_widening", False)
            ),
            lane2_distinct_cosigned=True,
        )
        if not pre_check.allowed:
            raise LookupError(pre_check.rejection_code or "ROLLBACK_BLOCKED")

        if not isinstance(self._bundle_archive, SyncWarmRingRollbackPort):
            raise RuntimeError("WARM_RING_ROLLBACK_PORT_UNSUPPORTED")
        req_lane = pre_check.required_lane
        proposer_oid: str | None = str(principal.entra_oid)
        safety_oid: str | None = None

        if req_lane is GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY:
            if not (
                principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
                or principal.has_permission(SystemPermission.PROMOTE_ROUTINE_NON_SAFETY_EPOCH)
            ):
                raise PermissionError("LANE1_ROLLBACK_REQUIRES_CATALOG_STEWARD")
            verdict, elapsed_ms = self._bundle_archive.rollback_to_warm_epoch(
                tenant_id=tenant_id,
                target_epoch_id=target_epoch_id,
                emergency_safety_brake=False,
                lane2_distinct_cosigned=False,
            )
        elif req_lane is GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE:
            if SystemRole.SAFETY_APPROVER not in principal.effective_roles:
                raise PermissionError("LANE3_EMERGENCY_ROLLBACK_REQUIRES_SAFETY_APPROVER")
            if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
                raise StepUpReauthRequiredError(
                    "STEP_UP_REAUTH_REQUIRED: Lane 3 emergency rollback requires <= 900s OIDC authentication."
                )
            proposer_oid = None
            safety_oid = str(principal.entra_oid)
            verdict, elapsed_ms = self._bundle_archive.rollback_to_warm_epoch(
                tenant_id=tenant_id,
                target_epoch_id=target_epoch_id,
                emergency_safety_brake=True,
                lane2_distinct_cosigned=False,
            )
        else:
            prof = await self._governance_repo.get_tenant_profile(tenant_id) or {}
            existing = prof.get("pending_rollback_proposal")
            has_safety = SystemRole.SAFETY_APPROVER in principal.effective_roles
            action = (lane2_action or "AUTO").strip().upper()
            should_stage = action == "STAGE_PROPOSAL" or (
                action == "AUTO"
                and (
                    not isinstance(existing, Mapping)
                    or str(existing.get("target_epoch_id")) != target_epoch_id
                    or not has_safety
                )
            )
            if should_stage:
                if not ({SystemRole.CATALOG_STEWARD, SystemRole.SAFETY_APPROVER} & principal.effective_roles):
                    raise PermissionError("LANE2_ROLLBACK_REQUIRES_AUTHORIZED_PROPOSER")
                prop: JsonObject = {
                    "proposal_id": str(uuid4()),
                    "target_epoch_id": target_epoch_id,
                    "from_epoch_id": str(active_entry["cartridge_epoch_id"]) if active_entry and active_entry.get("cartridge_epoch_id") is not None else None,
                    "proposer_entra_oid": str(principal.entra_oid),
                    "proposer_display_name": principal.display_name,
                    "required_lane": GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY.value,
                    "staged_at_utc": datetime.now(timezone.utc).isoformat(),
                }
                await self._governance_repo.execute_warm_ring_epoch_rollback(
                    tenant_id,
                    target_epoch_id=target_epoch_id,
                    actor_oid=principal.entra_oid,
                    emergency_safety_brake=False,
                    reason=f"STAGE_LANE2_ROLLBACK:{json.dumps(prop, sort_keys=True)}",
                )
                return (
                    202,
                    {
                        "status": "PENDING_LANE2_ROLLBACK_COUNTERSIGN",
                        "allowed": False,
                        "required_lane": GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY.value,
                        "pending_rollback_proposal": prop,
                        "warm_ring": list(self._bundle_archive.list_warm_ring_status(tenant_id)),
                    },
                )

            if not has_safety:
                raise PermissionError("LANE2_ROLLBACK_REQUIRES_SAFETY_APPROVER_COUNTERSIGNATURE")
            if not isinstance(existing, Mapping) or str(existing.get("target_epoch_id")) != target_epoch_id:
                raise LookupError("NO_MATCHING_PENDING_ROLLBACK_PROPOSAL")
            if str(principal.entra_oid) == str(existing.get("proposer_entra_oid")):
                raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")
            if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
                raise StepUpReauthRequiredError(
                    "STEP_UP_REAUTH_REQUIRED: Lane 2 rollback countersign requires <= 900s OIDC authentication."
                )
            proposer_oid = str(existing["proposer_entra_oid"])
            safety_oid = str(principal.entra_oid)
            verdict, elapsed_ms = self._bundle_archive.rollback_to_warm_epoch(
                tenant_id=tenant_id,
                target_epoch_id=target_epoch_id,
                emergency_safety_brake=False,
                lane2_distinct_cosigned=True,
            )

        await self._governance_repo.execute_warm_ring_epoch_rollback(
            tenant_id,
            target_epoch_id=target_epoch_id,
            actor_oid=principal.entra_oid,
            emergency_safety_brake=emergency_safety_brake,
            reason=f"ROLLED_BACK:{verdict.required_lane.value}",
        )

        seal_payload: JsonObject = {
            "action": "ROLLBACK_RESTORE_EPOCH",
            "seal_event_kind": "ROLLBACK_RESTORE_EPOCH",
            "tenant_id": str(tenant_id),
            "target_epoch_id": target_epoch_id,
            "new_activation_seq": verdict.next_monotonic_activation_seq,
            "governance_lane": verdict.required_lane.value,
            "proposer_entra_oid": proposer_oid,
            "safety_approver_entra_oid": safety_oid,
        }
        worm_event_id: str | None = None
        if self._worm is not None:
            payload_sha = hashlib.sha256(canonicalize_jcs_bytes(seal_payload)).hexdigest()
            pin = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_mode.value,
                    reason_code=f"ROLLBACK_RESTORE_EPOCH:{verdict.required_lane.value}",
                    decision_payload=seal_payload,
                )
            )
            worm_event_id = str(pin.event_id)

        return (
            200,
            {
                "status": "ROLLED_BACK",
                "allowed": True,
                "seal_event_kind": "ROLLBACK_RESTORE_EPOCH",
                "required_lane": verdict.required_lane.value,
                "new_activation_seq": verdict.next_monotonic_activation_seq,
                "elapsed_ms": elapsed_ms,
                "worm_event_id": worm_event_id,
                "pending_rollback_proposal": None,
                "warm_ring": list(self._bundle_archive.list_warm_ring_status(tenant_id)),
            },
        )

    propose_or_execute_warm_rollback = execute_governed_warm_ring_rollback

    def evaluate_draft_commit_fence(
        self,
        *,
        tenant_id: UUID,
        quote_pinned_activation_seq: int,
        lines: Sequence[JsonObject],
    ) -> QuoteCommitEpochFenceVerdict:
        self.assert_quote_plane_mount_healthy(tenant_id)
        ring = list(self._bundle_archive.list_warm_ring_status(tenant_id))
        active_seq = max((int(str(r.get("activation_seq") or 1)) for r in ring), default=1)

        recalled = (
            frozenset(self._governance_repo.get_recalled_families_sync(tenant_id))
            if isinstance(self._governance_repo, SyncRecallRadarPort)
            else frozenset()
        )
        discontinued = (
            frozenset(self._governance_repo.get_discontinued_families_sync(tenant_id))
            if isinstance(self._governance_repo, SyncRecallRadarPort)
            else frozenset()
        )

        typed_lines = tuple(
            QuoteLineActiveEpochCheck(
                line_number=int(str(ln["line_number"])),
                tag_number=str(ln["tag_number"]),
                family_code=str(ln["family_code"]),
                selected_option_tokens=tuple(
                    str(t) for t in (ln.get("selected_option_tokens") or ())  # type: ignore[union-attr]
                ),
            )
            for ln in lines
        )
        return evaluate_quote_commit_epoch_fence(
            quote_pinned_activation_seq=quote_pinned_activation_seq,
            active_tenant_activation_seq=active_seq,
            lines=typed_lines,
            recalled_families=recalled,
            discontinued_families=discontinued,
        )

    async def evaluate_draft_commit_fence_async(
        self,
        *,
        tenant_id: UUID,
        quote_pinned_activation_seq: int,
        lines: Sequence[JsonObject],
    ) -> QuoteCommitEpochFenceVerdict:
        self.assert_quote_plane_mount_healthy(tenant_id)
        ring = await self._hydrate_warm_ring_from_pg_if_available_async(tenant_id)
        active_seq = max((int(str(r.get("activation_seq") or 1)) for r in ring), default=1)
        recalled = await self._governance_repo.list_recalled_family_codes_async(tenant_id)
        discontinued = await self._governance_repo.list_discontinued_family_codes_async(tenant_id)
        typed_lines = tuple(
            QuoteLineActiveEpochCheck(
                line_number=int(str(ln["line_number"])),
                tag_number=str(ln["tag_number"]),
                family_code=str(ln["family_code"]),
                selected_option_tokens=tuple(
                    str(t) for t in (ln.get("selected_option_tokens") or ())  # type: ignore[union-attr]
                ),
            )
            for ln in lines
        )
        return evaluate_quote_commit_epoch_fence(
            quote_pinned_activation_seq=quote_pinned_activation_seq,
            active_tenant_activation_seq=active_seq,
            lines=typed_lines,
            recalled_families=recalled,
            discontinued_families=discontinued,
        )

    evaluate_quote_commit_fence = evaluate_draft_commit_fence

    def evaluate_zero_history_family_crucible(
        self,
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
        precedent_case_count: int = 0,
    ) -> ZeroHistoryFamilyCrucibleScorecard:
        return self._crucible_runner.evaluate_family_crucible(
            tenant_id=tenant_id,
            build_id=build_id,
            family_code=family_code,
            precedent_case_count=precedent_case_count,
        )

    async def query_hybrid_retrieval_async(
        self,
        *,
        tenant_id: UUID,
        query_text: str,
        market_channel_code: str | None = None,
        top_k: int = 5,
    ) -> tuple[JsonObject, ...]:
        self.assert_quote_plane_mount_healthy(tenant_id)
        retriever = self._retrieval_port or self._bundle_archive.get_active_retriever_for_tenant(tenant_id)
        if retriever is None:
            return ()
        ring = await self._hydrate_warm_ring_from_pg_if_available_async(tenant_id)
        active_entry = next((r for r in ring if bool(r.get("is_active"))), None)
        epoch_sha = (
            str(active_entry.get("epoch_sha256") or "").strip().lower()
            if active_entry is not None
            else ""
        )
        act_seq = (
            int(str(active_entry.get("activation_seq") or 0))
            if active_entry is not None
            else 0
        )
        is_valid_epoch = (
            len(epoch_sha) == 64
            and epoch_sha != ("0" * 64)
            and all(c in "0123456789abcdef" for c in epoch_sha)
            and act_seq >= 1
        )
        if not is_valid_epoch and self._catalog_studio_uc is not None:
            cand_sha, cand_seq = await self._catalog_studio_uc.get_active_epoch_binding_async(
                tenant_id
            )
            cand_norm = str(cand_sha or "").strip().lower()
            if (
                len(cand_norm) == 64
                and cand_norm != ("0" * 64)
                and all(c in "0123456789abcdef" for c in cand_norm)
                and int(cand_seq) >= 1
            ):
                epoch_sha = cand_norm
                act_seq = int(cand_seq)
                is_valid_epoch = True
        if not is_valid_epoch:
            return ()

        eff_channel = (market_channel_code or "DOMESTIC_DEFAULT").strip().upper()
        raw_lens = (
            self._governance_repo.get_market_lens_sync(tenant_id, eff_channel)
            if isinstance(self._governance_repo, SyncMarketLensLookupPort)
            else None
        )
        lens: MarketChannelLensSpec | None = None
        if isinstance(raw_lens, MarketChannelLensSpec):
            lens = raw_lens
        elif isinstance(raw_lens, Mapping):
            norm_lens: dict[str, object] = {str(k): v for k, v in raw_lens.items()}
            if "channel_code" not in norm_lens and "lens_code" in norm_lens:
                norm_lens["channel_code"] = str(norm_lens["lens_code"] or eff_channel)
            if norm_lens.get("channel_code"):
                lens = _lens_from_dict(norm_lens)
        if lens is None and self._catalog_studio_uc is not None:
            lenses_map = await self._catalog_studio_uc.load_market_lenses_by_code_async(tenant_id)
            lens = lenses_map.get(eff_channel)

        res = await retriever.retrieve_candidates(
            CatalogRetrievalQuery(
                tenant_id=tenant_id,
                cartridge_epoch_sha=epoch_sha,
                pinned_activation_seq=act_seq,
                query_text=query_text,
                market_channel_code=market_channel_code,
                top_k=top_k,
            )
        )
        out: list[JsonObject] = []
        for cand in res.candidates:
            display_prefix = (
                apply_partner_model_prefix_rebrand(cand.family_code, lens)
                if lens is not None
                else (cand.model_prefix or cand.family_code)
            )
            out.append(
                {
                    "family_code": cand.family_code,
                    "channel_model_prefix": display_prefix,
                    "fused_score_scaled_int": cand.fused_score_scaled_int,
                    "retrieval_mode": res.rrf_profile.value,
                    "winning_facet": cand.winning_facet.value,
                }
            )
        return tuple(out)

    @staticmethod
    def _evaluate_finops_gate_from_budget_state(
        fin: Mapping[str, object],
        *,
        uncached_ocr_page_count: int,
        cached_ocr_page_count: int,
        vision_sieve_triggered_slice_count: int,
        guild_cegar_slice_count: int,
        is_lane3_emergency_safety_hotfix: bool = False,
    ) -> SupplyFinOpsGateVerdict:
        est = estimate_batch_admission_cost_micro_inr(
            uncached_ocr_page_count=uncached_ocr_page_count,
            cached_ocr_page_count=cached_ocr_page_count,
            vision_sieve_triggered_slice_count=vision_sieve_triggered_slice_count,
            guild_cegar_slice_count=guild_cegar_slice_count,
        )
        return evaluate_supply_finops_gate(
            mtd_settled_spend_micro_inr=int(str(fin.get("mtd_settled_spend_micro_inr") or 0)),
            daily_settled_spend_micro_inr=int(str(fin.get("daily_settled_spend_micro_inr") or 0)),
            estimated_batch_cost_micro_inr=est,
            monthly_ceiling_micro_inr=int(
                str(fin.get("monthly_ceiling_micro_inr") or DEFAULT_MONTHLY_CEILING_MICRO_INR)
            ),
            daily_soft_cap_micro_inr=int(
                str(fin.get("daily_soft_cap_micro_inr") or SUPPLY_DAILY_SOFT_CAP_MICRO_INR)
            ),
            per_batch_cap_micro_inr=int(
                str(fin.get("per_batch_cap_micro_inr") or SUPPLY_PER_BATCH_CAP_MICRO_INR)
            ),
            lane3_emergency_reserve_micro_inr=int(
                str(fin.get("lane3_reserve_micro_inr") or DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR)
            ),
            is_lane3_emergency_safety_hotfix=is_lane3_emergency_safety_hotfix,
        )

    @staticmethod
    def _parse_retail_payload_rate_cards(
        retail_payload: Mapping[str, object],
        *,
        next_version_number: int,
        calibration_source: str,
        usd_to_inr_reference: Decimal = Decimal("86.5000"),
    ) -> list[dict[str, object]]:
        ver = max(2, int(next_version_number))
        fx = Decimal(str(usd_to_inr_reference))
        fx_bps = int((fx * Decimal("10000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        out_cards: list[dict[str, object]] = []

        explicit_cards = retail_payload.get("rate_cards")
        if isinstance(explicit_cards, Sequence) and not isinstance(explicit_cards, (str, bytes)):
            for raw_rc in explicit_cards:
                if isinstance(raw_rc, CalibratedRateCardRegistrationCommand):
                    cmd = raw_rc
                elif isinstance(raw_rc, Mapping):
                    cmd = CalibratedRateCardRegistrationCommand(
                        rate_card_id=str(raw_rc.get("rate_card_id") or ""),
                        provider=str(raw_rc.get("provider") or ""),
                        model_or_sku=str(raw_rc.get("model_or_sku") or ""),
                        price_per_1k_pages_micro_usd=int(raw_rc.get("price_per_1k_pages_micro_usd", 0)),
                        price_per_1m_in_uncached_micro_usd=int(
                            raw_rc.get("price_per_1m_in_uncached_micro_usd", 0)
                        ),
                        price_per_1m_in_cached_micro_usd=int(
                            raw_rc.get("price_per_1m_in_cached_micro_usd", 0)
                        ),
                        price_per_1m_out_micro_usd=int(raw_rc.get("price_per_1m_out_micro_usd", 0)),
                        usd_to_inr_bps=int(raw_rc.get("usd_to_inr_bps") or fx_bps),
                        calibration_source=calibration_source,
                    )
                else:
                    continue
                out_cards.append(
                    {
                        "rate_card_id": cmd.rate_card_id,
                        "provider": cmd.provider,
                        "model_or_sku": cmd.model_or_sku,
                        "price_per_1k_pages_micro_usd": cmd.price_per_1k_pages_micro_usd,
                        "price_per_1m_in_uncached_micro_usd": cmd.price_per_1m_in_uncached_micro_usd,
                        "price_per_1m_in_cached_micro_usd": cmd.price_per_1m_in_cached_micro_usd,
                        "price_per_1m_out_micro_usd": cmd.price_per_1m_out_micro_usd,
                        "usd_to_inr_bps": cmd.usd_to_inr_bps,
                        "calibration_source": cmd.calibration_source,
                    }
                )
            if out_cards:
                return out_cards

        llm_buckets: dict[str, _LlmBucket] = {}
        raw_items = retail_payload.get("Items")
        items_seq = raw_items if isinstance(raw_items, Sequence) and not isinstance(raw_items, (str, bytes)) else ()
        for item in items_seq:
            if not isinstance(item, Mapping):
                continue
            currency = str(item.get("currencyCode") or "INR").strip().upper()
            if currency != "INR":
                continue
            raw_price_str = str(
                item.get("retailPrice") if item.get("retailPrice") is not None else item.get("unitPrice") or "0"
            )
            inr_unit_price = Decimal(raw_price_str)
            if inr_unit_price < Decimal("0"):
                continue

            service_name = str(item.get("serviceName") or "").lower()
            sku_name = str(item.get("skuName") or item.get("armSkuName") or "standard").strip()
            meter_name = str(item.get("meterName") or "").strip()
            product_name = str(item.get("productName") or "").strip()
            combined_desc = f"{service_name} {product_name} {sku_name} {meter_name}".lower()
            uom = str(item.get("unitOfMeasure") or "1K").upper()

            is_doc_intel = (
                "document intelligence" in combined_desc
                or "form recognizer" in combined_desc
                or (
                    "cognitive services" in service_name
                    and any(k in combined_desc for k in ("prebuilt", "layout", "pages", "s0"))
                    and "token" not in combined_desc
                )
            )
            if is_doc_intel:
                per_1k_inr = inr_unit_price if ("1K" in uom or "1000" in uom) else (inr_unit_price * Decimal("1000"))
                micro_usd_1k = max(
                    0,
                    int(
                        ((per_1k_inr / fx) * Decimal(MICRO_INR_PER_INR)).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                    ),
                )
                slug = f"azure-di-{sku_name.lower().replace(' ', '-')[:58]}:v{ver}"
                cmd = CalibratedRateCardRegistrationCommand(
                    rate_card_id=slug,
                    provider="AZURE_DI",
                    model_or_sku=sku_name[:80],
                    price_per_1k_pages_micro_usd=micro_usd_1k,
                    price_per_1m_in_uncached_micro_usd=0,
                    price_per_1m_in_cached_micro_usd=0,
                    price_per_1m_out_micro_usd=0,
                    usd_to_inr_bps=fx_bps,
                    calibration_source=calibration_source,
                )
                out_cards.append(
                    {
                        "rate_card_id": cmd.rate_card_id,
                        "provider": cmd.provider,
                        "model_or_sku": cmd.model_or_sku,
                        "price_per_1k_pages_micro_usd": cmd.price_per_1k_pages_micro_usd,
                        "price_per_1m_in_uncached_micro_usd": cmd.price_per_1m_in_uncached_micro_usd,
                        "price_per_1m_in_cached_micro_usd": cmd.price_per_1m_in_cached_micro_usd,
                        "price_per_1m_out_micro_usd": cmd.price_per_1m_out_micro_usd,
                        "usd_to_inr_bps": cmd.usd_to_inr_bps,
                        "calibration_source": cmd.calibration_source,
                    }
                )
            elif any(k in service_name for k in ("openai", "foundry", "cognitive services")):
                per_1m_inr = inr_unit_price * Decimal("1000") if ("1K" in uom or "1000" in uom) else inr_unit_price
                micro_usd_1m = max(
                    0,
                    int(
                        ((per_1m_inr / fx) * Decimal(MICRO_INR_PER_INR)).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                    ),
                )
                leg_hint = f"{sku_name} {meter_name}".lower()
                base_sku = sku_name
                for strip_tok in ("cached input", "cached", "output", "completion", "input", "prompt"):
                    idx_tok = base_sku.lower().find(strip_tok)
                    if idx_tok > 2:
                        base_sku = base_sku[:idx_tok].strip(" -_/")
                        break
                bucket_key = (base_sku or sku_name).lower().replace(" ", "-")
                bucket = llm_buckets.get(bucket_key)
                if bucket is None:
                    bucket = _LlmBucket(sku_label=base_sku or sku_name)
                    llm_buckets[bucket_key] = bucket
                if "cached" in leg_hint and "uncached" not in leg_hint:
                    bucket.cached = micro_usd_1m
                elif any(k in leg_hint for k in ("out", "output", "completion")):
                    bucket.out = micro_usd_1m
                else:
                    bucket.uncached = micro_usd_1m

        for b_key, b_vals in sorted(llm_buckets.items()):
            slug = f"azure-openai-{b_key[:54]}:v{ver}"
            cmd = CalibratedRateCardRegistrationCommand(
                rate_card_id=slug,
                provider="AZURE_OPENAI",
                model_or_sku=b_vals.sku_label[:80],
                price_per_1k_pages_micro_usd=0,
                price_per_1m_in_uncached_micro_usd=b_vals.uncached,
                price_per_1m_in_cached_micro_usd=b_vals.cached,
                price_per_1m_out_micro_usd=b_vals.out,
                usd_to_inr_bps=fx_bps,
                calibration_source=calibration_source,
            )
            out_cards.append(
                {
                    "rate_card_id": cmd.rate_card_id,
                    "provider": cmd.provider,
                    "model_or_sku": cmd.model_or_sku,
                    "price_per_1k_pages_micro_usd": cmd.price_per_1k_pages_micro_usd,
                    "price_per_1m_in_uncached_micro_usd": cmd.price_per_1m_in_uncached_micro_usd,
                    "price_per_1m_in_cached_micro_usd": cmd.price_per_1m_in_cached_micro_usd,
                    "price_per_1m_out_micro_usd": cmd.price_per_1m_out_micro_usd,
                    "usd_to_inr_bps": cmd.usd_to_inr_bps,
                    "calibration_source": cmd.calibration_source,
                }
            )
        return out_cards

    def estimate_and_check_batch_finops(
        self,
        *,
        tenant_id: UUID,
        uncached_ocr_page_count: int,
        cached_ocr_page_count: int,
        vision_sieve_triggered_slice_count: int,
        guild_cegar_slice_count: int,
        is_lane3_emergency_safety_hotfix: bool = False,
    ) -> SupplyFinOpsGateVerdict:
        if not isinstance(self._governance_repo, SyncFinOpsBudgetStatePort):
            raise RuntimeError("ASYNC_FINOPS_GATE_REQUIRED_IN_CLOUD_RUNTIME")
        fin = {str(k): v for k, v in self._governance_repo.get_finops_budget_state_sync(tenant_id).items()}
        return self._evaluate_finops_gate_from_budget_state(
            fin,
            uncached_ocr_page_count=uncached_ocr_page_count,
            cached_ocr_page_count=cached_ocr_page_count,
            vision_sieve_triggered_slice_count=vision_sieve_triggered_slice_count,
            guild_cegar_slice_count=guild_cegar_slice_count,
            is_lane3_emergency_safety_hotfix=is_lane3_emergency_safety_hotfix,
        )

    async def estimate_and_check_batch_finops_async(
        self,
        *,
        tenant_id: UUID,
        uncached_ocr_page_count: int,
        cached_ocr_page_count: int,
        vision_sieve_triggered_slice_count: int,
        guild_cegar_slice_count: int,
        is_lane3_emergency_safety_hotfix: bool = False,
    ) -> SupplyFinOpsGateVerdict:
        fin = await self._governance_repo.get_finops_budget_state(tenant_id)
        return self._evaluate_finops_gate_from_budget_state(
            fin,
            uncached_ocr_page_count=uncached_ocr_page_count,
            cached_ocr_page_count=cached_ocr_page_count,
            vision_sieve_triggered_slice_count=vision_sieve_triggered_slice_count,
            guild_cegar_slice_count=guild_cegar_slice_count,
            is_lane3_emergency_safety_hotfix=is_lane3_emergency_safety_hotfix,
        )

    estimate_finops_batch = estimate_and_check_batch_finops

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
    ) -> JsonObject:
        if new_monthly_ceiling_micro_inr <= 0:
            raise ValueError("new_monthly_ceiling_micro_inr must be > 0.")
        if new_monthly_ceiling_micro_inr > SUPPLY_WALL_FOUR_MONTHLY_CEILING_MICRO_INR:
            raise ValueError("WALL4_MONTHLY_CEILING_EXCEEDED")
        fin_before = await self._governance_repo.get_finops_budget_state(tenant_id)
        old_val = int(fin_before.get("monthly_ceiling_micro_inr") or DEFAULT_MONTHLY_CEILING_MICRO_INR)

        payload: JsonObject = {
            "action": "FINOPS_MONTHLY_ENVELOPE_TOPUP",
            "new_monthly_ceiling_micro_inr": new_monthly_ceiling_micro_inr,
            "previous_monthly_ceiling_micro_inr": old_val,
            "reason": reason,
            "tenant_id": str(tenant_id),
        }
        payload_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
        worm_seq: int | None = None
        worm_event_id: str | None = None
        if self._worm is not None:
            receipt = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=tenant_id,
                    event_type=WormGovernanceEventType.FINOPS_ENVELOPE_TOPUP,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=entra_tid,
                    entra_oid=actor_oid,
                    actor_display_snapshot=actor_display_name,
                    roles_exercised=roles_exercised,
                    token_uti=token_uti,
                    auth_mode=auth_mode,
                    reason_code="FINOPS_ADMIN_SIGNED_ENVELOPE_TOPUP",
                    decision_payload=payload,
                )
            )
            worm_seq = receipt.seq_id
            worm_event_id = str(receipt.event_id)

        await self._governance_repo.apply_finops_ceiling_topup(
            tenant_id,
            actor_oid=actor_oid,
            actor_display_name=actor_display_name,
            new_monthly_ceiling_micro_inr=new_monthly_ceiling_micro_inr,
            reason=reason,
            worm_event_id=worm_event_id,
        )
        return {
            "tenant_id": str(tenant_id),
            "previous_monthly_ceiling_micro_inr": old_val,
            "new_monthly_ceiling_micro_inr": new_monthly_ceiling_micro_inr,
            "payload_sha256": payload_sha,
            "worm_chain_seq": worm_seq,
        }

    top_up_finops_envelope = apply_signed_finops_topup

    async def sync_and_calibrate_finops_retail_rates(
        self,
        *,
        tenant_id: UUID,
        billing_period_yyyymm: str,
        retail_payload_override: JsonObject | None = None,
        cost_management_billed_total_inr: Decimal | None = None,
        csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
        next_version_number: int = 2,
    ) -> JsonObject:
        if self._forbid_retail_payload_override and retail_payload_override is not None:
            raise ValueError(
                "FINOPS_OVERRIDE_FORBIDDEN_IN_CLOUD: retail_payload_override is forbidden in cloud runtime."
            )
        retail_payload = (
            dict(retail_payload_override)
            if retail_payload_override is not None
            else (await self._retail_meters.fetch_retail_prices_inr() if self._retail_meters else {"Items": []})
        )
        eff_actuals = cost_management_billed_total_inr
        if eff_actuals is None and self._cost_actuals is not None:
            eff_actuals = await self._cost_actuals.query_billing_period_actuals_inr(
                billing_period_yyyymm=billing_period_yyyymm
            )
        fin = await self._governance_repo.get_finops_budget_state(tenant_id)
        submeter_micro = int(fin.get("mtd_settled_spend_micro_inr") or 0)
        if eff_actuals is not None:
            calibration_source = "AZURE_COST_MANAGEMENT_QUERY"
            billed_micro = int(
                (eff_actuals * Decimal(MICRO_INR_PER_INR)).quantize(
                    Decimal("1"),
                    rounding=ROUND_HALF_UP,
                )
            )
        elif csp_sku_hour_samples:
            calibration_source = "CSP_ARM_SKU_HOURS_FALLBACK"
            billed_micro = sum(s.total_micro_inr for s in csp_sku_hour_samples) or submeter_micro
        else:
            calibration_source = DEFAULT_RETAIL_CALIBRATION_SOURCE
            billed_micro = submeter_micro
        parsed_rate_cards = self._parse_retail_payload_rate_cards(
            retail_payload,
            next_version_number=next_version_number,
            calibration_source=calibration_source,
        )
        cal_payload: JsonObject = {
            "billing_period_yyyymm": billing_period_yyyymm,
            "version_number": next_version_number,
            "calibration_source": calibration_source,
            "rate_cards": parsed_rate_cards,
            "submeter_estimated_micro_inr": submeter_micro,
            "billed_actual_micro_inr": billed_micro,
            "item_count": len(retail_payload.get("Items") or ()),  # type: ignore[arg-type]
        }
        return await self._governance_repo.save_calibrated_finops_retail_rates(
            tenant_id,
            billing_period_yyyymm=billing_period_yyyymm,
            version_number=next_version_number,
            calibration_payload=cal_payload,
        )

    async def sync_and_calibrate_finops_retail_rates_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        billing_period_yyyymm: str,
        retail_payload_override: JsonObject | None = None,
        cost_management_billed_total_inr: Decimal | None = None,
        csp_sku_hour_samples: Sequence[ArmSkuUsageHoursSample] = (),
        next_version_number: int = 2,
    ) -> tuple[FinOpsRetailCalibrationReceiptDto, str]:
        cal_res = await self.sync_and_calibrate_finops_retail_rates(
            tenant_id=principal.tenant_id,
            billing_period_yyyymm=billing_period_yyyymm,
            retail_payload_override=retail_payload_override,
            cost_management_billed_total_inr=cost_management_billed_total_inr,
            csp_sku_hour_samples=csp_sku_hour_samples,
            next_version_number=next_version_number,
        )
        raw_cards = cal_res.get("rate_cards")
        meter_count = len(raw_cards) if isinstance(raw_cards, Sequence) and not isinstance(raw_cards, (str, bytes)) else 0
        payload_sha = hashlib.sha256(canonicalize_jcs_bytes(cal_res)).hexdigest()
        receipt = await self._governance_repo.save_calibrated_finops_retail_rates_typed_async(
            principal.tenant_id,
            billing_period_yyyymm=billing_period_yyyymm,
            version_number=next_version_number,
            calibrated_meter_count=meter_count,
            calibration_payload_sha256=payload_sha,
        )
        return receipt, "0/0"

    async def list_vertical_pack_bindings_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> tuple[StratumBetaPackPin, ...]:
        _ = min_wal_lsn
        if self._pack_loader is None:
            return ()
        return await self._pack_loader.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)

    async def bind_vertical_pack_dual_key_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        secondary_proposer_oid: UUID,
        pack_code: str,
        pack_version: str,
        rationale: str,
    ) -> tuple[StratumBetaPackPin, str]:
        if principal.entra_oid == secondary_proposer_oid:
            raise PermissionError("DUAL_KEY_COUNTERSIGN_REQUIRES_DISTINCT_ENTRA_OID")
        if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Vertical pack binding requires <= 900s OIDC authentication."
            )
        if self._pack_loader is None:
            raise RuntimeError("NORMATIVE_PACK_LOADER_REQUIRED_FOR_PACK_BINDING")
        code_norm, ver_norm = self._validate_vertical_pack_exists(
            pack_code=pack_code,
            pack_version=pack_version,
        )
        envelope = self._pack_loader.load_signed_pack_envelope(
            vertical_slug=code_norm,
            pack_semver=ver_norm,
        )
        worm_event_id: UUID | None = None
        wal_lsn = "0/0"
        if self._worm is not None:
            bind_payload: JsonObject = {
                "action": "BIND_VERTICAL_PACK_DUAL_KEY",
                "pack_code": code_norm,
                "pack_version": ver_norm,
                "pack_jcs_sha256": envelope.pack_jcs_sha256,
                "secondary_proposer_oid": str(secondary_proposer_oid),
                "rationale": rationale,
                "tenant_id": str(principal.tenant_id),
            }
            payload_sha = hashlib.sha256(canonicalize_jcs_bytes(bind_payload)).hexdigest()
            receipt = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_mode.value,
                    reason_code=STRATUM_BETA_RATIFICATION_REASON_CODE,
                    decision_payload=bind_payload,
                )
            )
            worm_event_id = UUID(str(receipt.event_id))
            wal_lsn = f"0/{receipt.seq_id:X}"
        return envelope.to_pack_pin(ratification_worm_event_id=worm_event_id), wal_lsn

    async def mutate_supply_compilation_brake_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        engaged: bool,
        reason_code: str,
        rationale: str,
    ) -> tuple[bool, str]:
        clean_rationale = rationale.strip()
        if not (SUPPLY_BRAKE_MIN_RATIONALE_CHARS <= len(clean_rationale) <= SUPPLY_BRAKE_MAX_RATIONALE_CHARS):
            raise ValueError("SUPPLY_BRAKE_RATIONALE_BOUNDS_VIOLATION")
        if engaged:
            if principal.auth_age_seconds < 0:
                raise StepUpReauthRequiredError(
                    "STEP_UP_REAUTH_REQUIRED: Brake engagement requires valid OIDC authentication."
                )
        else:
            if not (0 <= principal.auth_age_seconds <= SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS):
                raise StepUpReauthRequiredError(
                    f"STEP_UP_REAUTH_REQUIRED: Brake release requires <= {SUPPLY_BRAKE_RESUME_MAX_AUTH_AGE_SECONDS}s OIDC authentication."
                )
        if self._brake_repo is not None:
            await self._brake_repo.set_brake_state_async(
                tenant_id=principal.tenant_id,
                engaged=engaged,
                reason=clean_rationale,
                actor_oid=principal.entra_oid,
            )
        if self._autonomy_repo is not None:
            self._autonomy_repo.set_kill_switch_state(
                tenant_id=principal.tenant_id,
                engaged=engaged,
                operator_id=str(principal.entra_oid),
                reason=clean_rationale,
            )
        wal_lsn = "0/0"
        if self._worm is not None:
            brake_payload: JsonObject = {
                "action": "MUTATE_SUPPLY_COMPILATION_BRAKE",
                "engaged": engaged,
                "reason_code": reason_code,
                "rationale": clean_rationale,
                "tenant_id": str(principal.tenant_id),
            }
            payload_sha = hashlib.sha256(canonicalize_jcs_bytes(brake_payload)).hexdigest()
            receipt = await self._worm.append_signed_governance_pin(
                WormGovernancePinInput(
                    event_id=uuid4(),
                    tenant_id=principal.tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=payload_sha,
                    claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                    entra_tid=principal.entra_tid,
                    entra_oid=principal.entra_oid,
                    actor_display_snapshot=principal.display_name,
                    roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                    token_uti=principal.token_uti,
                    auth_mode=principal.auth_mode.value,
                    reason_code="SUPPLY_COMPILATION_BRAKE_MUTATION",
                    decision_payload=brake_payload,
                )
            )
            wal_lsn = f"0/{receipt.seq_id:X}"
        return engaged, wal_lsn

    async def list_supply_governance_proposals_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        status_filter: SupplyProposalStatus | str | None = None,
        limit: int = 50,
    ) -> tuple[SupplyGovernanceProposalRecord, ...]:
        eff_status: SupplyProposalStatus | None = (
            status_filter
            if isinstance(status_filter, SupplyProposalStatus)
            else (SupplyProposalStatus(status_filter.strip().upper()) if status_filter and status_filter.strip() else None)
        )
        repo = self._require_proposal_repo()
        return await repo.list_proposals_ro_async(
            tenant_id=principal.tenant_id,
            status_filter=eff_status,
            limit=limit,
        )

    async def create_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_kind: SupplyProposalKind | str,
        target_ref: str,
        premise_state_sha256: str,
        payload_json: str,
        justification: str,
        ttl_hours: int = 24,
    ) -> tuple[SupplyGovernanceProposalRecord, str]:
        eff_kind = (
            proposal_kind
            if isinstance(proposal_kind, SupplyProposalKind)
            else SupplyProposalKind(str(proposal_kind).strip().upper())
        )
        if principal.auth_age_seconds < 0:
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Native 2-Touch proposal requires valid OIDC authentication."
            )
        clean_just = justification.strip()
        if len(clean_just) < 6:
            raise ValueError("PROPOSAL_JUSTIFICATION_TOO_SHORT")
        assert_wall1_commercial_free(clean_just, field_name="justification")
        assert_wall1_commercial_free(payload_json, field_name="payload_json")
        if eff_kind is SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION:
            cand_code, cand_ver = self._extract_pack_code_and_version_from_proposal(
                target_ref=target_ref,
                payload_json=payload_json,
            )
            self._validate_vertical_pack_exists(pack_code=cand_code, pack_version=cand_ver)
        uti_sha = hashlib.sha256((principal.token_uti or str(uuid4())).encode("utf-8")).hexdigest()
        roles_t = tuple(sorted(r.value for r in principal.effective_roles))
        repo = self._require_proposal_repo()
        rec = await repo.create_proposal_async(
            tenant_id=principal.tenant_id,
            proposal_kind=eff_kind,
            target_ref=target_ref.strip(),
            premise_state_sha256=premise_state_sha256.strip().lower(),
            payload_json=payload_json,
            justification=clean_just,
            proposer_oid=principal.entra_oid,
            proposer_display_name=principal.display_name,
            proposer_roles=roles_t,
            proposer_uti_sha256=uti_sha,
            proposer_auth_age_seconds=int(principal.auth_age_seconds),
            ttl_hours=max(1, min(72, int(ttl_hours))),
        )
        return rec, "0/0"

    async def _dispatch_ratified_supply_proposal_mutation_async(
        self,
        *,
        countersigner_principal: AuthenticatedPrincipal,
        proposal: SupplyGovernanceProposalRecord,
    ) -> None:
        from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
            StatutoryCertificateRecord,
        )
        from src.core.shared_kernel.supply.supply_join_contracts import (
            CrossSliceJoinRevocationRequestDto,
            CrossSliceLinkStatus,
            JoinDualKeyAuthorityRole,
        )

        raw_payload: Mapping[str, object] = {}
        if proposal.payload_json and proposal.payload_json.strip():
            parsed = json.loads(proposal.payload_json)
            if isinstance(parsed, Mapping):
                raw_payload = parsed

        kind = proposal.proposal_kind
        tid = countersigner_principal.tenant_id

        if kind in (SupplyProposalKind.EPOCH_PROMOTION_SEAL, SupplyProposalKind.E0_SOLO_BREAK_GLASS_SEAL):
            is_e0_break_glass = kind is SupplyProposalKind.E0_SOLO_BREAK_GLASS_SEAL
            if self._catalog_studio_uc is not None:
                prop_roles = frozenset(
                    SupplyRole(rc)
                    for rc in proposal.proposer_roles
                    if rc in SupplyRole._value2member_map_
                ) or frozenset({SupplyRole.CATALOG_STEWARD})
                cs_roles_supply = frozenset(
                    SupplyRole(r.value)
                    for r in countersigner_principal.effective_roles
                    if r.value in SupplyRole._value2member_map_
                ) or frozenset({SupplyRole.SAFETY_APPROVER})
                proposer_att = ActorSignatureAttestation(
                    entra_oid=proposal.proposer_oid,
                    roles=prop_roles,
                    token_uti=proposal.proposer_uti_sha256,
                    auth_age_seconds=int(proposal.proposer_auth_age_seconds),
                )
                safety_att = ActorSignatureAttestation(
                    entra_oid=countersigner_principal.entra_oid,
                    roles=cs_roles_supply,
                    token_uti=countersigner_principal.token_uti,
                    auth_age_seconds=int(countersigner_principal.auth_age_seconds),
                )
                mut_prof = BuildSafetyMutationProfile(
                    is_emergency_revocation_or_hotfix=bool(
                        raw_payload.get(
                            "is_emergency_revocation_or_hotfix",
                            raw_payload.get("is_emergency_safety_revocation_or_recall", False),
                        )
                    ),
                    is_monotone_safety_tightening_only=bool(
                        raw_payload.get("is_monotone_safety_tightening_only", False)
                    ),
                    leaf_c2_physics_or_cad_changed=bool(
                        raw_payload.get(
                            "leaf_c2_physics_or_cad_changed",
                            raw_payload.get("touches_leaf_policy_physics_or_safety", not is_e0_break_glass),
                        )
                    ),
                    safety_or_escape_drg_changed=bool(
                        raw_payload.get(
                            "safety_or_escape_drg_changed",
                            raw_payload.get("widens_pressure_temp_or_material_envelope", False),
                        )
                    ),
                    touched_t1_cert_or_t3_normative_pack=bool(
                        raw_payload.get(
                            "touched_t1_cert_or_t3_normative_pack",
                            raw_payload.get("touches_statutory_cert_or_hazardous_ex", False),
                        )
                    ),
                    directional_safety_tightening_present=bool(
                        raw_payload.get("directional_safety_tightening_present", False)
                    ),
                    overrode_red_safety_ticket=bool(
                        raw_payload.get(
                            "overrode_red_safety_ticket",
                            raw_payload.get("relaxes_safety_divisor_or_veto_rule", False),
                        )
                    ),
                    touched_safety_banned_legacy_mapping=bool(
                        raw_payload.get("touched_safety_banned_legacy_mapping", False)
                    ),
                )
                await self._catalog_studio_uc.promote_or_brake_three_lane_epoch(
                    tenant_id=tid,
                    mutation_profile=mut_prof,
                    proposer_attestation=proposer_att,
                    safety_countersigner_attestation=safety_att,
                    single_executive_break_glass_enabled=is_e0_break_glass,
                    seal_event_kind=str(raw_payload.get("seal_event_kind") or "PROMOTE_NEW_EPOCH"),
                    in_flight_quote_mode=str(
                        raw_payload.get("in_flight_quote_mode") or "BENIGN_ROUTINE_PIN_PRESERVING"
                    ),
                    actor_principal=countersigner_principal,
                )
            elif self._epoch_release_uc is not None:
                await self._epoch_release_uc.seal_baseline_epoch(
                    countersigner_principal,
                    requested_epoch_code=(
                        str(raw_payload["requested_epoch_code"])
                        if raw_payload.get("requested_epoch_code")
                        else None
                    ),
                    rationale=proposal.justification,
                )
            return

        if kind is SupplyProposalKind.LANE2_RULE_OR_JOIN_ACTIVATION:
            join_id_raw = str(
                raw_payload.get("join_id")
                or raw_payload.get("edge_id")
                or (
                    proposal.target_ref.removeprefix("join:")
                    if proposal.target_ref.startswith("join:")
                    else ""
                )
            ).strip()
            overlay_id_raw = str(
                raw_payload.get("overlay_id")
                or (
                    proposal.target_ref.removeprefix("overlay:")
                    if proposal.target_ref.startswith("overlay:")
                    else ""
                )
            ).strip()
            if join_id_raw and self._cross_slice_join_port is not None:
                exp_status = str(
                    raw_payload.get("expected_current_status") or "CONFIRMED_ACTIVE"
                ).strip().upper()
                prop_role_str = str(
                    raw_payload.get("proposer_authority_role") or "CATALOG_STEWARD_PROPOSER"
                ).strip().upper()
                rev_dto = CrossSliceJoinRevocationRequestDto(
                    edge_id=UUID(join_id_raw),
                    expected_current_status=CrossSliceLinkStatus(exp_status),
                    revocation_reason=proposal.justification[:512],
                    proposer_actor_sub=str(proposal.proposer_oid),
                    proposer_authority_role=JoinDualKeyAuthorityRole(prop_role_str),
                    proposer_auth_age_seconds=int(proposal.proposer_auth_age_seconds),
                    approver_actor_sub=str(countersigner_principal.entra_oid),
                    approver_authority_role=JoinDualKeyAuthorityRole.SAFETY_APPROVER_COUNTERSIGNER,
                    approver_auth_age_seconds=int(countersigner_principal.auth_age_seconds),
                    requires_z1_dual_key=True,
                )
                await self._cross_slice_join_port.revoke_cross_slice_join_async(
                    principal=countersigner_principal,
                    request=rev_dto,
                )
            elif overlay_id_raw and len(overlay_id_raw) == 36 and self._catalog_studio_uc is not None:
                await self._catalog_studio_uc.countersign_pending_safety_overlay(
                    tenant_id=tid,
                    overlay_id=UUID(overlay_id_raw),
                    safety_countersigner_entra_oid=countersigner_principal.entra_oid,
                    safety_auth_age_seconds=int(countersigner_principal.auth_age_seconds),
                )
            return

        if kind in (
            SupplyProposalKind.STATUTORY_CERT_RATIFICATION,
            SupplyProposalKind.STATUTORY_CERT_REVOCATION,
        ):
            lifecycle_st = (
                "REVOKED" if kind is SupplyProposalKind.STATUTORY_CERT_REVOCATION else "ACTIVE"
            )
            cert_num = str(
                raw_payload.get("cert_number")
                or proposal.target_ref.removeprefix("cert:")
                or "CERT-2TOUCH"
            ).strip()
            juris_code = str(raw_payload.get("jurisdiction_code") or "IECEX").strip().upper()
            notified_body = str(
                raw_payload.get("issuing_notified_body") or "Notified Certification Body"
            ).strip()
            vf_raw = str(raw_payload.get("valid_from_date") or datetime.now(timezone.utc).date().isoformat())
            vu_raw = raw_payload.get("valid_until_date")
            valid_from = date.fromisoformat(vf_raw[:10])
            valid_until = date.fromisoformat(str(vu_raw)[:10]) if vu_raw else None
            cov_raw = raw_payload.get("covered_families")
            covered_fams = (
                tuple(str(f).strip().upper() for f in cov_raw if str(f).strip())
                if isinstance(cov_raw, Sequence) and not isinstance(cov_raw, (str, bytes))
                else ()
            )
            if self._safety_standards_uc is not None:
                await self._safety_standards_uc.upsert_statutory_certificate(
                    countersigner_principal,
                    cert_number=cert_num,
                    jurisdiction_code=juris_code,
                    issuing_notified_body=notified_body,
                    valid_from_date=valid_from,
                    valid_until_date=valid_until,
                    lifecycle_status=lifecycle_st,
                    covered_families=covered_fams,
                    scope_summary=proposal.justification,
                )
            elif self._rule_graph_port is not None:
                cert_id_str = str(raw_payload.get("cert_id") or uuid4())
                await self._rule_graph_port.upsert_statutory_certificate_async(
                    tid,
                    actor_oid=countersigner_principal.entra_oid,
                    certificate=StatutoryCertificateRecord(
                        cert_id=cert_id_str,
                        cert_number=cert_num,
                        jurisdiction_code=juris_code,
                        issuing_notified_body=notified_body,
                        valid_from_date=valid_from,
                        valid_until_date=valid_until,
                        lifecycle_status=lifecycle_st,
                        covered_families=covered_fams,
                    ),
                )
            return

        if kind is SupplyProposalKind.SAFETY_RECALL_ACTIVATION:
            fam_code = str(
                raw_payload.get("family_code")
                or proposal.target_ref.removeprefix("family:").removeprefix("recall:")
            ).strip().upper()
            bad_ep_raw = raw_payload.get("bad_epoch_id")
            bad_epoch_id = str(bad_ep_raw).strip() if bad_ep_raw else None
            if fam_code:
                await self._governance_repo.record_family_safety_recall(
                    tid,
                    family_code=fam_code,
                    bad_epoch_id=bad_epoch_id,
                    actor_oid=countersigner_principal.entra_oid,
                )
                self.trigger_safety_recall_on_family(tid, fam_code, bad_epoch_id)
            return

        if kind is SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION:
            pack_code, pack_ver = self._extract_pack_code_and_version_from_proposal(
                target_ref=proposal.target_ref,
                payload_json=proposal.payload_json,
            )
            if pack_code and self._pack_loader is not None:
                await self.bind_vertical_pack_dual_key_async(
                    countersigner_principal,
                    secondary_proposer_oid=proposal.proposer_oid,
                    pack_code=pack_code,
                    pack_version=pack_ver,
                    rationale=proposal.justification,
                )
            return

    async def countersign_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        expected_premise_state_sha256: str,
        countersign_note: str = "",
    ) -> tuple[SupplyGovernanceProposalRecord, str]:
        if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Countersigning requires <= 900s OIDC authentication."
            )
        assert_wall1_commercial_free(countersign_note, field_name="countersign_note")
        repo = self._require_proposal_repo()
        existing = await repo.get_proposal_ro_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
        )
        if existing is None:
            raise KeyError(f"SUPPLY_PROPOSAL_NOT_FOUND:{proposal_id}")
        if existing.status is not SupplyProposalStatus.PENDING_PEER:
            raise LookupError(f"SUPPLY_PROPOSAL_NOT_PENDING:{existing.status.value}")
        if datetime.now(timezone.utc) > existing.expires_at_utc:
            raise LookupError("SUPPLY_PROPOSAL_EXPIRED")
        if existing.proposer_oid == principal.entra_oid:
            raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")
        cs_uti_sha = hashlib.sha256((principal.token_uti or str(uuid4())).encode("utf-8")).hexdigest()
        if existing.proposer_uti_sha256 == cs_uti_sha:
            raise PermissionError("DISTINCT_TOKEN_UTI_REQUIRED_FOR_2TOUCH_SOD")
        cs_roles = tuple(sorted(r.value for r in principal.effective_roles))
        combined_roles = set(existing.proposer_roles) | set(cs_roles)
        if SystemRole.SAFETY_APPROVER.value not in combined_roles:
            raise PermissionError("AT_LEAST_ONE_SAFETY_APPROVER_REQUIRED")
        if existing.premise_state_sha256 != expected_premise_state_sha256.strip().lower():
            raise LookupError("PROPOSAL_PREMISE_DRIFT_409")

        kind_to_worm_event: dict[SupplyProposalKind, WormGovernanceEventType] = {
            SupplyProposalKind.EPOCH_PROMOTION_SEAL: WormGovernanceEventType.EPOCH_WORM_SEALED,
            SupplyProposalKind.LANE2_RULE_OR_JOIN_ACTIVATION: WormGovernanceEventType.LANE2_RULE_OR_JOIN_ACTIVATED,
            SupplyProposalKind.STATUTORY_CERT_RATIFICATION: WormGovernanceEventType.STATUTORY_CERT_RATIFIED,
            SupplyProposalKind.STATUTORY_CERT_REVOCATION: WormGovernanceEventType.STATUTORY_CERT_REVOKED,
            SupplyProposalKind.SAFETY_RECALL_ACTIVATION: WormGovernanceEventType.SAFETY_RECALL_TRIGGERED,
            SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION: WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
            SupplyProposalKind.E0_SOLO_BREAK_GLASS_SEAL: WormGovernanceEventType.E0_BREAK_GLASS_SOLO_SEAL,
        }
        clean_note = countersign_note.strip()[:400]
        clean_premise = expected_premise_state_sha256.strip().lower()

        def _build_pin_input(
            *,
            reason_code: str,
            payload: JsonObject,
        ) -> WormGovernancePinInput | None:
            if self._worm is None:
                return None
            p_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
            return WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=principal.tenant_id,
                event_type=kind_to_worm_event.get(
                    existing.proposal_kind,
                    WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                ),
                file_sha256=p_sha,
                claim_check_uri=f"claim://worm-governance-pins/{p_sha}",
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=cs_roles,
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                reason_code=reason_code,
                decision_payload=payload,
            )

        if existing.proposal_kind is SupplyProposalKind.VERTICAL_PACK_BINDING_MUTATION:
            pack_code, pack_ver = self._extract_pack_code_and_version_from_proposal(
                target_ref=existing.target_ref,
                payload_json=existing.payload_json,
            )
            if pack_code and self._pack_loader is not None:
                code_norm, ver_norm = self._validate_vertical_pack_exists(
                    pack_code=pack_code,
                    pack_version=pack_ver,
                )
                envelope = self._pack_loader.load_signed_pack_envelope(
                    vertical_slug=code_norm,
                    pack_semver=ver_norm,
                )
                bind_payload: JsonObject = {
                    "action": "BIND_VERTICAL_PACK_DUAL_KEY",
                    "proposal_id": str(proposal_id),
                    "proposal_kind": existing.proposal_kind.value,
                    "target_ref": existing.target_ref,
                    "pack_code": code_norm,
                    "pack_version": ver_norm,
                    "pack_jcs_sha256": envelope.pack_jcs_sha256,
                    "premise_state_sha256": existing.premise_state_sha256,
                    "proposer_oid": str(existing.proposer_oid),
                    "secondary_proposer_oid": str(existing.proposer_oid),
                    "countersigner_oid": str(principal.entra_oid),
                    "proposer_auth_age_seconds": int(existing.proposer_auth_age_seconds),
                    "countersigner_auth_age_seconds": int(principal.auth_age_seconds),
                    "proposer_token_uti_sha256": existing.proposer_uti_sha256,
                    "countersigner_token_uti_sha256": cs_uti_sha,
                    "rationale": existing.justification,
                    "countersign_note": clean_note,
                    "tenant_id": str(principal.tenant_id),
                }
                outcome = await repo.countersign_proposal_atomic_async(
                    tenant_id=principal.tenant_id,
                    proposal_id=proposal_id,
                    expected_premise_state_sha256=clean_premise,
                    countersigner_oid=principal.entra_oid,
                    countersigner_display_name=principal.display_name,
                    countersigner_roles=cs_roles,
                    countersigner_uti_sha256=cs_uti_sha,
                    countersigner_auth_age_seconds=int(principal.auth_age_seconds),
                    countersign_note=clean_note,
                    worm_pin_input=_build_pin_input(
                        reason_code=STRATUM_BETA_RATIFICATION_REASON_CODE,
                        payload=bind_payload,
                    ),
                    vertical_pack_binding=AtomicVerticalPackBindingSpec(
                        vertical_slug=code_norm,
                        pack_semver=ver_norm,
                        pack_jcs_sha256=envelope.pack_jcs_sha256,
                        actor_display_name=principal.display_name,
                    ),
                )
                return outcome.ratified_proposal, outcome.committed_wal_lsn

        if existing.proposal_kind is SupplyProposalKind.SAFETY_RECALL_ACTIVATION:
            raw_payload: Mapping[str, object] = (
                json.loads(existing.payload_json) if existing.payload_json.strip() else {}
            )
            fam_code = str(
                raw_payload.get("family_code")
                or existing.target_ref.removeprefix("family:").removeprefix("recall:")
            ).strip().upper()
            bad_ep_raw = raw_payload.get("bad_epoch_id")
            bad_epoch_id = str(bad_ep_raw).strip() if bad_ep_raw else ""
            recall_payload: JsonObject = {
                "action": "SUPPLY_2TOUCH_PROPOSAL_RATIFIED",
                "proposal_id": str(proposal_id),
                "proposal_kind": existing.proposal_kind.value,
                "target_ref": existing.target_ref,
                "family_code": fam_code,
                "bad_epoch_id": bad_epoch_id or None,
                "premise_state_sha256": existing.premise_state_sha256,
                "proposer_oid": str(existing.proposer_oid),
                "countersigner_oid": str(principal.entra_oid),
                "proposer_auth_age_seconds": int(existing.proposer_auth_age_seconds),
                "countersigner_auth_age_seconds": int(principal.auth_age_seconds),
                "countersign_note": clean_note,
            }
            outcome = await repo.countersign_proposal_atomic_async(
                tenant_id=principal.tenant_id,
                proposal_id=proposal_id,
                expected_premise_state_sha256=clean_premise,
                countersigner_oid=principal.entra_oid,
                countersigner_display_name=principal.display_name,
                countersigner_roles=cs_roles,
                countersigner_uti_sha256=cs_uti_sha,
                countersigner_auth_age_seconds=int(principal.auth_age_seconds),
                countersign_note=clean_note,
                worm_pin_input=_build_pin_input(
                    reason_code=f"SUPPLY_2TOUCH_RATIFIED:{existing.proposal_kind.value}",
                    payload=recall_payload,
                ),
                safety_recall=(
                    AtomicSafetyRecallSpec(
                        family_code=fam_code,
                        bad_epoch_id=bad_epoch_id,
                        actor_display_name=principal.display_name,
                    )
                    if fam_code
                    else None
                ),
            )
            if fam_code:
                self.trigger_safety_recall_on_family(
                    principal.tenant_id, fam_code, bad_epoch_id or None
                )
            return outcome.ratified_proposal, outcome.committed_wal_lsn

        await self._dispatch_ratified_supply_proposal_mutation_async(
            countersigner_principal=principal,
            proposal=existing,
        )

        # Callees for EPOCH_PROMOTION_SEAL, E0_SOLO_BREAK_GLASS_SEAL, STATUTORY_CERT_*, and
        # join: revocations already append their own canonical WORM row; emit the top-level pin
        # inside the atomic proposal-ratification tx only when no domain WORM pin was written.
        callee_emitted_worm = (
            existing.proposal_kind
            in (
                SupplyProposalKind.EPOCH_PROMOTION_SEAL,
                SupplyProposalKind.E0_SOLO_BREAK_GLASS_SEAL,
                SupplyProposalKind.STATUTORY_CERT_RATIFICATION,
                SupplyProposalKind.STATUTORY_CERT_REVOCATION,
            )
            or (
                existing.proposal_kind is SupplyProposalKind.LANE2_RULE_OR_JOIN_ACTIVATION
                and self._cross_slice_join_port is not None
                and ("join:" in existing.target_ref or "join_id" in existing.payload_json or "edge_id" in existing.payload_json)
            )
        )
        pin_payload: JsonObject = {
            "action": "SUPPLY_2TOUCH_PROPOSAL_RATIFIED",
            "proposal_id": str(proposal_id),
            "proposal_kind": existing.proposal_kind.value,
            "target_ref": existing.target_ref,
            "premise_state_sha256": existing.premise_state_sha256,
            "proposer_oid": str(existing.proposer_oid),
            "countersigner_oid": str(principal.entra_oid),
            "proposer_auth_age_seconds": int(existing.proposer_auth_age_seconds),
            "countersigner_auth_age_seconds": int(principal.auth_age_seconds),
            "countersign_note": clean_note,
        }
        outcome = await repo.countersign_proposal_atomic_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            expected_premise_state_sha256=clean_premise,
            countersigner_oid=principal.entra_oid,
            countersigner_display_name=principal.display_name,
            countersigner_roles=cs_roles,
            countersigner_uti_sha256=cs_uti_sha,
            countersigner_auth_age_seconds=int(principal.auth_age_seconds),
            countersign_note=clean_note,
            worm_pin_input=(
                None
                if callee_emitted_worm
                else _build_pin_input(
                    reason_code=f"SUPPLY_2TOUCH_RATIFIED:{existing.proposal_kind.value}",
                    payload=pin_payload,
                )
            ),
        )
        return outcome.ratified_proposal, outcome.committed_wal_lsn

    async def reject_supply_governance_proposal_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        reject_reason: str,
    ) -> tuple[SupplyGovernanceProposalRecord, str]:
        clean_reason = reject_reason.strip()
        if len(clean_reason) < 3:
            raise ValueError("REJECT_REASON_TOO_SHORT")
        assert_wall1_commercial_free(clean_reason, field_name="reject_reason")
        repo = self._require_proposal_repo()
        rec = await repo.reject_proposal_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            rejector_oid=principal.entra_oid,
            reject_reason=clean_reason[:400],
        )
        return rec, "0/0"


__all__ = [
    "TenantGovernanceAndFinOpsUseCase",
]

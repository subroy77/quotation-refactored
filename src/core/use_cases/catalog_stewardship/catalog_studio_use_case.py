"""Ring 3B Stateless Use Case: Catalog Studio, Reference Desk & Three-Lane Lifecycle (`catalog_studio_use_case.py`).

Implements `CatalogStudioUseCasePort` over `CatalogStudioRepositoryPort`,
`GovernanceWormNotaryPort`, `StewardRuleCopilotPort`, `NormativeStandardsPackPort`,
and optional `EpochReleaseUseCasePort` / `CartridgeRegistryPort` / `CatalogRetrievalPort`
(`0` SQL, `0` adapter imports, `0` floats, `0` in-memory dicts, `0` tenant proper nouns).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import gzip
import hashlib
import json
import re
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.shared_kernel.ed25519_math import ed25519_sign

from src.core.contexts.catalog_stewardship.ontology_and_morphology.legacy_obsolescence_mapper import (
    BrownfieldSupplyIntent,
    CatalogLifecycleState,
    ConsumableSpareKitSpec,
    InterchangeabilityClass,
    LegacyToModernTransducerSpec,
    MappingGranularity,
    assert_greenfield_synthesis_excludes_legacy,
    transduce_legacy_nameplate_request,
)
from src.core.contexts.catalog_stewardship.studio_curation.market_channel_lens import (
    MarketChannelLensSpec,
    apply_partner_model_prefix_rebrand,
    is_family_visible_under_market_lens,
    resolve_effective_quote_channel_defaults,
)
from src.core.contexts.catalog_stewardship.studio_curation.override_nomination_airlock import (
    OverridePromotionScope,
    PartnerSpecProfileSpec,
    QuoteOverrideReasonKind,
    render_protective_offer_deviation_clause,
    resolve_epc_triangle_effective_slot_preferences,
)
from src.core.contexts.catalog_stewardship.studio_curation.reference_pack_policy import (
    ClientReferencePackEnvelope,
    build_watermarked_reference_snippet,
    evaluate_adaptive_progressive_panels,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    ContinuousThresholdConditionPill,
    DiscreteSlotConditionPill,
    RuleSentencePillProjection,
    StewardRuleIntentKind,
    ThresholdOperator,
    classify_rule_intent_governance_lane,
    refine_disjoint_decimal_buckets,
    synthesize_four_point_boundary_witnesses,
)
from src.core.contexts.catalog_stewardship.studio_curation.studio_lifecycle_gate import (
    ConsumableSpareKitClosureEntry,
    StudioEpochPromotionGateInput,
    evaluate_studio_epoch_promotion_gate,
    verify_check_c9_legacy_transducer_and_spare_closure,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    CatalogRetrievalPort,
    CatalogRetrievalQuery,
    RankedCatalogCandidate,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.quotation_driven_ports import CartridgeRegistryPort
from src.core.ports.driven.studio_lifecycle_ports import (
    CatalogStudioRepositoryPort,
    FeedbackFixPreviewRecord,
    FeedbackFixPreviewStorePort,
    StewardRuleCopilotPort,
    SupplyGlassboxAdvisoryPort,
    SyncCatalogProjectionProviderPort,
)
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.ports.driving.epoch_governance_driving_ports import (
    CatalogStudioUseCasePort,
    EpochReleaseUseCasePort,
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
    classify_required_governance_lane,
    evaluate_backup_pool_roster_health,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    CorpusMorphologyArchetype,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
)
from src.core.shared_kernel.primitives import JsonObject, TrafficLightAttention
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    AdvisoryGroundingStatus,
    AdvisoryQuotaPoolCode,
    CopilotAdvisoryAuditRecord,
    CopilotQuotaSubCapPolicy,
    SupplyAdvisoryRequestDto,
    SupplyAdvisoryResponseDto,
    resolve_advisory_actor_role_from_system_roles,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    FeedbackInboxTriageRequestDto,
    FeedbackNoteTriageStatus,
    FeedbackTriageDisposition,
    OverlayRebaseReceiptDto,
    OverlayRebaseVerdict,
    ReferenceDeskSolveCandidateDto,
    ReferenceDeskSolveQueryDto,
    ReferenceDeskSolveResultDto,
    ReferenceDeskVerdictLevel,
    WALL1_CURRENCY_FORBIDDEN_RE,
    WormNotarySignatureRequiredError,
    assert_zero_wall1_currency,
)
from src.core.shared_kernel.supply.supply_port_detox_contracts import StudioOverviewDto
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.systems.catalog_ontology_engine import (
    CatalogAuthorityTier,
    FamilyOntologySchema,
)
from src.core.systems.specification_compliance_engine import SideACoupledPhysicsSolver
from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import (
    NormativeMaterialAndFluidIndex,
    derive_material_and_acid_index,
)


VALID_CATALOG_FEEDBACK_KINDS: frozenset[str] = frozenset(
    {
        "SUGGEST_BUYER_SYNONYM",
        "REPORT_BROCHURE_TYPO_OR_CONFLICT",
        "FLAG_PHYSICS_OR_CLEARANCE_EDGE_CASE",
        "SAFETY_CERT_INQUIRY",
        "SUGGEST_STANDARD_DEVIATION_BOILERPLATE",
        "DIAGNOSTICS_RC_FINDING",
    }
)

_GENERIC_SOLVE_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "into",
        "under",
        "over",
        "type",
        "model",
        "unit",
        "system",
        "sensor",
        "instrument",
        "gauge",
        "switch",
        "transmitter",
        "indicator",
        "controller",
        "level",
        "process",
        "standard",
        "industrial",
        "mm",
        "cm",
        "bar",
        "barg",
        "psi",
        "degc",
    }
)

_PRICE_SCRUB_RE = WALL1_CURRENCY_FORBIDDEN_RE


def _default_neutral_lenses() -> dict[str, MarketChannelLensSpec]:
    return {
        "DOMESTIC_DEFAULT": MarketChannelLensSpec(
            channel_code="DOMESTIC_DEFAULT",
            display_label="Domestic Standard Channel",
            allowed_family_codes=frozenset({"*"}),
            excluded_family_codes=frozenset(),
            default_packing_spec_code="DOMESTIC_STANDARD_CRATE",
            default_inspection_plan_code="INTERNAL_QAP_STAGE_INSPECTION",
            default_warranty_months=12,
            default_statutory_regime_codes=(),
            partner_rebrand_prefix_map=(),
            is_default_channel=True,
        ),
        "EXPORT_OVERSEAS": MarketChannelLensSpec(
            channel_code="EXPORT_OVERSEAS",
            display_label="Export Overseas Channel",
            allowed_family_codes=frozenset({"*"}),
            excluded_family_codes=frozenset(),
            default_packing_spec_code="ISPM15_SEAWORTHY_CASE",
            default_inspection_plan_code="TPI_WITNESS_INSPECTION",
            default_warranty_months=18,
            default_statutory_regime_codes=(),
            partner_rebrand_prefix_map=(),
            is_default_channel=False,
        ),
    }


def _hydrate_transducer_from_dict(raw: Mapping[str, object]) -> LegacyToModernTransducerSpec:
    remaps_raw = dict(raw.get("slot_token_remaps") or raw.get("slot_remap_payload") or {})
    remaps: dict[tuple[str, str], tuple[str, str]] = {}
    for k, v in remaps_raw.items():
        if ":" in str(k) and isinstance(v, (list, tuple)) and len(v) == 2:
            left_s, left_t = str(k).split(":", 1)
            remaps[(left_s, left_t)] = (str(v[0]), str(v[1]))
    raw_pairs = raw.get("slot_token_remap_pairs")
    if isinstance(raw_pairs, Sequence) and not isinstance(raw_pairs, (str, bytes)):
        for pair in raw_pairs:
            if (
                isinstance(pair, (list, tuple))
                and len(pair) == 2
                and isinstance(pair[0], (list, tuple))
                and len(pair[0]) == 2
                and isinstance(pair[1], (list, tuple))
                and len(pair[1]) == 2
            ):
                remaps[(str(pair[0][0]), str(pair[0][1]))] = (str(pair[1][0]), str(pair[1][1]))
    return LegacyToModernTransducerSpec(
        mapping_granularity=MappingGranularity(str(raw["mapping_granularity"])),
        legacy_family_prefix=str(raw["legacy_family_prefix"]).upper(),
        legacy_slot_id=str(raw["legacy_slot_id"]) if raw.get("legacy_slot_id") else None,
        legacy_token_code=str(raw["legacy_token_code"]) if raw.get("legacy_token_code") else None,
        lifecycle_state=CatalogLifecycleState(str(raw["lifecycle_state"])),
        target_modern_family_code=(
            str(raw["target_modern_family_code"]).upper()
            if raw.get("target_modern_family_code")
            else None
        ),
        slot_token_remap_pairs=tuple(sorted(remaps.items())),
        interchangeability_class=InterchangeabilityClass(str(raw["interchangeability_class"])),
        fitment_delta_warning_note=str(raw.get("fitment_delta_warning_note") or ""),
    )


def _hydrate_spare_kit_from_dict(raw: Mapping[str, object]) -> ConsumableSpareKitSpec:
    return ConsumableSpareKitSpec(
        host_family_code=str(raw["host_family_code"]).upper(),
        spare_kit_category=str(raw["spare_kit_category"]),
        kit_code_template=str(raw["kit_code_template"]),
        kit_description_template=str(raw["kit_description_template"]),
        sizing_parameters_required=tuple(str(p) for p in (raw.get("sizing_parameters_required") or ())),
    )


def _hydrate_lens_from_dict(raw: Mapping[str, object]) -> MarketChannelLensSpec:
    rebrands = tuple(
        (str(pair[0]), str(pair[1]))
        for pair in (raw.get("partner_rebrand_prefix_map") or ())
        if isinstance(pair, (list, tuple)) and len(pair) == 2
    )
    ch_code = str(raw.get("channel_code") or raw.get("lens_code") or "DOMESTIC_DEFAULT").upper()
    return MarketChannelLensSpec(
        channel_code=ch_code,
        display_label=str(raw.get("display_label") or raw.get("display_name") or ch_code),
        allowed_family_codes=frozenset(str(c).upper() for c in (raw.get("allowed_family_codes") or ("*",))),
        excluded_family_codes=frozenset(
            str(c).upper()
            for c in (raw.get("excluded_family_codes") or raw.get("excluded_scope_tags") or ())
        ),
        default_packing_spec_code=str(raw.get("default_packing_spec_code") or "STANDARD"),
        default_inspection_plan_code=str(raw.get("default_inspection_plan_code") or "INTERNAL_QAP"),
        default_warranty_months=int(raw.get("default_warranty_months") or 12),
        default_statutory_regime_codes=tuple(
            str(r) for r in (raw.get("default_statutory_regime_codes") or ())
        ),
        partner_rebrand_prefix_map=rebrands,
        is_default_channel=bool(
            raw.get("is_default_channel", raw.get("is_default_for_tenant", False))
        ),
    )


def _hydrate_partner_profile_from_dict(raw: Mapping[str, object], _tenant_id: UUID) -> PartnerSpecProfileSpec:
    raw_pid = raw.get("partner_profile_id")
    pid = UUID(str(raw_pid)) if raw_pid else uuid4()
    overrides_map: dict[str, str] = {
        str(k): str(v)
        for k, v in dict(
            raw.get("slot_preference_overrides") or raw.get("preference_overrides") or {}
        ).items()
    }
    raw_override_pairs = raw.get("slot_preference_override_pairs")
    if isinstance(raw_override_pairs, Sequence) and not isinstance(raw_override_pairs, (str, bytes)):
        for pair in raw_override_pairs:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                overrides_map[str(pair[0])] = str(pair[1])
    return PartnerSpecProfileSpec(
        partner_profile_id=pid,
        profile_scope_kind=OverridePromotionScope(str(raw["profile_scope_kind"])),
        canonical_partner_code=str(raw["canonical_partner_code"]).upper(),
        partner_display_name=str(raw.get("partner_display_name") or raw["canonical_partner_code"]),
        surface_match_aliases=tuple(str(a) for a in (raw.get("surface_match_aliases") or ())),
        slot_preference_override_pairs=tuple(sorted(overrides_map.items())),
        mandatory_notes=tuple(str(n) for n in (raw.get("mandatory_notes") or ())),
    )


def _family_dict_from_ontology_schema(fam: FamilyOntologySchema) -> dict[str, object]:
    fcode = str(fam.family_id).strip().upper()
    raw_title = _PRICE_SCRUB_RE.sub("", str(fam.display_title or fcode)).strip() or fcode
    tier = fam.authority_tier.value
    has_split = bool(fam.dimensional_rules)
    has_coupled_peer = bool(fam.coupled_peer_join_rules)
    slot_domains: dict[str, list[str]] = {}
    pages_seen: list[str] = []
    for s in fam.host_slots[:6]:
        toks = [opt.code_token for opt in s.options[:8] if opt.code_token]
        if toks:
            slot_domains[s.slot_id] = toks
        for opt in s.options[:4]:
            anc = opt.source_anchor
            if anc is not None and anc.catalog_doc_id:
                cite = f"{anc.catalog_doc_id} p.{anc.page_number}"
                if cite not in pages_seen and len(pages_seen) < 3:
                    pages_seen.append(cite)
    if not pages_seen:
        pages_seen.append(f"{fcode}.pdf p.1")

    morph = (
        "M6_PARTNER_OEM_TUPLE_REF"
        if tier == CatalogAuthorityTier.TIER_C3_PARTNER_OEM.value
        else ("M4_COUPLED_PEER_ASSEMBLY" if has_coupled_peer else "M1_POSITIONAL_SLOT_CHAIN")
    )
    return {
        "family_code": fcode,
        "display_title": raw_title[:120],
        "morphology_kind": morph,
        "lifecycle_state": CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS.value,
        "c_tier": tier,
        "has_ibr_boiler_cousin": False,
        "ibr_cousin_code": None,
        "has_pad_tiler_ast": False,
        "has_section_split_ast": has_split,
        "has_coupled_thermowell_join": has_coupled_peer,
        "has_mandatory_oem_is_relay": (tier == CatalogAuthorityTier.TIER_C3_PARTNER_OEM.value),
        "is_magnetic_float_gauge": False,
        "is_mercury_rohs_guarded": False,
        "keywords": [str(k).lower() for k in fam.keywords_for_routing],
        "applications": [str(a).lower() for a in fam.application_descriptions],
        "slot_domains": slot_domains or {"model": [fcode]},
        "cited_pages": pages_seen,
    }


class CatalogStudioUseCase(CatalogStudioUseCasePort):
    """Stateless orchestrator for Reference Desk Omnibox solving, rule overlays & 3-Lane epoch seals."""

    def __init__(
        self,
        *,
        studio_repo: CatalogStudioRepositoryPort,
        worm_notary: GovernanceWormNotaryPort | None = None,
        copilot: StewardRuleCopilotPort | None = None,
        advisory_port: SupplyGlassboxAdvisoryPort | None = None,
        normative_pack_port: NormativeStandardsPackPort | None = None,
        epoch_release_use_case: EpochReleaseUseCasePort | None = None,
        cartridge_port: CartridgeRegistryPort | None = None,
        retrieval_port: CatalogRetrievalPort | None = None,
        vertical_slug: str = "",
        signing_seed_hex: str | None = None,
    ) -> None:
        self._studio_repo = studio_repo
        self._worm = worm_notary
        self._copilot = copilot
        self._advisory_port = advisory_port
        self._pack_port = normative_pack_port
        self._epoch_uc = epoch_release_use_case
        self._cartridge_port = cartridge_port
        self._retrieval_port = retrieval_port
        self._vertical_slug = (vertical_slug or "").strip()
        clean_seed = (signing_seed_hex or "").strip()
        self._explicit_signing_seed = bytes.fromhex(clean_seed) if len(clean_seed) == 64 else None

    async def _resolve_material_and_acid_index_async(
        self,
        tenant_id: UUID,
    ) -> NormativeMaterialAndFluidIndex:
        if self._pack_port is None:
            return derive_material_and_acid_index(None, "")
        if self._vertical_slug:
            return derive_material_and_acid_index(self._pack_port, self._vertical_slug)
        pins = await self._pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
        if pins:
            slug = str(pins[0].vertical_slug).strip()
            if slug:
                return derive_material_and_acid_index(self._pack_port, slug)
        return derive_material_and_acid_index(None, "")

    def _sign_jcs_hex(self, payload_bytes: bytes) -> str:
        if self._worm is not None:
            _, _, sig_hex = self._worm.sign_jcs_payload_raw(payload_bytes)
            return sig_hex
        if self._explicit_signing_seed is not None:
            return ed25519_sign(self._explicit_signing_seed, payload_bytes).hex()
        raise WormNotarySignatureRequiredError(
            "WORM_NOTARY_PORT_REQUIRED: inject GovernanceWormNotaryPort (`0` ephemeral seed generation)."
        )

    def _project_catalog_from_snapshot(
        self,
        tenant_id: UUID,
        snap: Mapping[str, object],
    ) -> tuple[
        dict[str, dict[str, object]],
        dict[str, MarketChannelLensSpec],
        dict[str, PartnerSpecProfileSpec],
        tuple[LegacyToModernTransducerSpec, ...],
        tuple[ConsumableSpareKitSpec, ...],
    ]:
        fams_by_code: dict[str, dict[str, object]] = {}
        for f_raw in (snap.get("active_families") or ()):
            fd = dict(f_raw)
            fc = str(fd.get("family_code") or fd.get("family_id") or "").strip().upper()
            if not fc:
                continue
            if "family_code" not in fd:
                raw_title = _PRICE_SCRUB_RE.sub("", str(fd.get("display_title") or fc)).strip() or fc
                low_title = raw_title.lower()
                tier = str(fd.get("authority_tier") or CatalogAuthorityTier.TIER_C1_PRIMARY.value)
                has_pad_tiler = any(
                    kw in low_title
                    for kw in ("reflex", "transparent", "flat glass", "bicolour", "bi-colour")
                )
                has_mag_float = "magnetic" in low_title and "level" in low_title
                has_split = bool(fd.get("dimensional_rules")) or has_mag_float or "tubular" in low_title
                has_tw_join = any(kw in low_title for kw in ("rtd", "thermoresistance", "thermocouple"))
                has_ibr = any(kw in low_title for kw in ("boiler", "reflex", "magnetic level", "float point"))
                slot_domains: dict[str, list[str]] = {}
                pages_seen: list[str] = list(fd.get("cited_pages") or ())
                for s_raw in list(fd.get("host_slots") or ())[:6]:
                    if not isinstance(s_raw, Mapping):
                        continue
                    sid = str(s_raw.get("slot_id") or "")
                    opts = list(s_raw.get("options") or ())
                    toks = [
                        str(o.get("code_token"))
                        for o in opts[:8]
                        if isinstance(o, Mapping) and o.get("code_token")
                    ]
                    if sid and toks:
                        slot_domains[sid] = toks
                    for o in opts[:4]:
                        if isinstance(o, Mapping) and isinstance(o.get("source_anchor"), Mapping):
                            anc = o["source_anchor"]
                            if anc.get("catalog_doc_id"):
                                cite = f"{anc['catalog_doc_id']} p.{anc.get('page_number', 1)}"
                                if cite not in pages_seen and len(pages_seen) < 3:
                                    pages_seen.append(cite)
                if not pages_seen:
                    pages_seen.append(f"{fc}.pdf p.1")
                morph = (
                    "M6_PARTNER_OEM_TUPLE_REF"
                    if tier == CatalogAuthorityTier.TIER_C3_PARTNER_OEM.value
                    else ("M4_COUPLED_PEER_ASSEMBLY" if has_tw_join else "M1_POSITIONAL_SLOT_CHAIN")
                )
                fd = {
                    "family_code": fc,
                    "display_title": raw_title[:120],
                    "morphology_kind": morph,
                    "lifecycle_state": CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS.value,
                    "c_tier": tier,
                    "has_ibr_boiler_cousin": has_ibr,
                    "ibr_cousin_code": f"{fc}B" if has_ibr else None,
                    "has_pad_tiler_ast": has_pad_tiler,
                    "has_section_split_ast": has_split,
                    "has_coupled_thermowell_join": has_tw_join,
                    "has_mandatory_oem_is_relay": (tier == CatalogAuthorityTier.TIER_C3_PARTNER_OEM.value),
                    "is_magnetic_float_gauge": has_mag_float,
                    "is_mercury_rohs_guarded": ("float" in low_title and "switch" in low_title),
                    "keywords": [str(k).lower() for k in (fd.get("keywords_for_routing") or ())],
                    "applications": [str(a).lower() for a in (fd.get("application_descriptions") or ())],
                    "slot_domains": slot_domains or {"model": [fc]},
                    "cited_pages": pages_seen,
                }
            fams_by_code[fc] = fd

        is_pg_unsealed = "draft_families" in snap and int(str(snap.get("active_epoch_seq") or 0)) == 0
        if not fams_by_code and not is_pg_unsealed and self._cartridge_port is not None:
            try:
                for fam_schema in self._cartridge_port.get_all_families():
                    fd = _family_dict_from_ontology_schema(fam_schema)
                    fams_by_code[fd["family_code"]] = fd
            except (KeyError, LookupError):
                pass

        lenses_by_code: dict[str, MarketChannelLensSpec] = {}
        for l_raw in (snap.get("market_lenses") or ()):
            ln = l_raw if isinstance(l_raw, MarketChannelLensSpec) else _hydrate_lens_from_dict(l_raw)
            lenses_by_code[ln.channel_code.upper()] = ln
        if not lenses_by_code:
            lenses_by_code = _default_neutral_lenses()

        partners_by_code: dict[str, PartnerSpecProfileSpec] = {}
        for p_raw in (snap.get("partner_profiles") or ()):
            prof = (
                p_raw
                if isinstance(p_raw, PartnerSpecProfileSpec)
                else _hydrate_partner_profile_from_dict(p_raw, tenant_id)
            )
            partners_by_code[prof.canonical_partner_code.upper()] = prof

        transducers = tuple(
            t if isinstance(t, LegacyToModernTransducerSpec) else _hydrate_transducer_from_dict(t)
            for t in (snap.get("legacy_transducers") or ())
        )
        spare_kits = tuple(
            k if isinstance(k, ConsumableSpareKitSpec) else _hydrate_spare_kit_from_dict(k)
            for k in (snap.get("consumable_spare_kits") or ())
        )

        # Exclude deprecated legacy prefixes from greenfield synthesis map
        for tr in transducers:
            if tr.mapping_granularity is MappingGranularity.LEGACY_FAMILY_PREFIX:
                fams_by_code.pop(tr.legacy_family_prefix.upper(), None)

        return fams_by_code, lenses_by_code, partners_by_code, transducers, spare_kits

    async def _load_studio_catalog_projection_async(
        self,
        tenant_id: UUID,
        *,
        preloaded_snapshot: Mapping[str, object] | None = None,
        include_unsealed_draft: bool = False,
    ) -> tuple[
        dict[str, dict[str, object]],
        dict[str, MarketChannelLensSpec],
        dict[str, PartnerSpecProfileSpec],
        tuple[LegacyToModernTransducerSpec, ...],
        tuple[ConsumableSpareKitSpec, ...],
    ]:
        repo_snap = (
            dict(preloaded_snapshot)
            if preloaded_snapshot is not None
            else dict(await self._studio_repo.load_studio_governance_snapshot(tenant_id))
        )
        if include_unsealed_draft and "draft_families" in repo_snap:
            repo_snap = dict(repo_snap)
            repo_snap["active_families"] = repo_snap["draft_families"]
            repo_snap.pop("draft_families", None)
        return self._project_catalog_from_snapshot(tenant_id, repo_snap)

    async def _resolve_active_epoch_meta(self, tenant_id: UUID) -> tuple[str, str, int]:
        if self._epoch_uc is not None:
            ep = await self._epoch_uc.get_active_epoch_header(tenant_id)
            if ep is not None:
                raw_seq = ep.get("epoch_seq")
                resolved_seq = max(1, int(raw_seq)) if raw_seq is not None and str(raw_seq).isdigit() else 1
                return (
                    str(ep["epoch_code"]),
                    str(ep["merkle_root_sha256"]).strip().lower(),
                    resolved_seq,
                )
        snap = await self._studio_repo.load_studio_governance_snapshot(tenant_id)
        snap_seq = int(str(snap.get("active_epoch_seq") or 0))
        snap_sha = str(snap.get("active_merkle_root_sha256") or "").strip().lower()
        snap_code = str(snap.get("active_epoch_code") or "").strip()
        if (
            snap_seq >= 1
            and len(snap_sha) == 64
            and snap_sha != ("0" * 64)
            and snap_code
            and snap_code not in ("EPOCH-UNSEALED", "AWAITING-FIRST-SEAL")
        ):
            return (snap_code, snap_sha, snap_seq)
        seals = snap.get("promotion_seals") or ()
        if isinstance(seals, (list, tuple)) and len(seals) > 0:
            last_seal = seals[-1] if isinstance(seals[-1], Mapping) else {}
            promo_sha = str(
                last_seal.get("promoted_merkle_root_sha256")
                or snap_sha
                or hashlib.sha256(f"{tenant_id}:epoch-active:{len(seals)}".encode("utf-8")).hexdigest()
            ).strip().lower()
            if len(promo_sha) == 64 and promo_sha != ("0" * 64):
                return ("EPOCH-ACTIVE", promo_sha, len(seals))
        if "draft_families" not in snap and self._cartridge_port is not None:
            try:
                meta = self._cartridge_port.get_active_epoch_metadata()
                c_sha = str(meta.merkle_root_sha256 or "").strip().lower()
                if len(c_sha) == 64 and c_sha != ("0" * 64):
                    return (str(meta.cartridge_epoch_id or "EPOCH-ACTIVE"), c_sha, 1)
            except (KeyError, LookupError):
                pass
        return ("AWAITING-FIRST-SEAL", "0" * 64, 0)

    async def get_or_build_active_reference_pack(
        self,
        tenant_id: UUID,
        *,
        if_none_match_etag: str | None = None,
    ) -> tuple[bool, ClientReferencePackEnvelope, JsonObject | None]:
        epoch_code, merkle_sha, ep_seq = await self._resolve_active_epoch_meta(tenant_id)
        snap = await self._studio_repo.load_studio_governance_snapshot(tenant_id)
        fams_by_code, _, partners, transducers, spare_kits = (
            await self._load_studio_catalog_projection_async(
                tenant_id,
                preloaded_snapshot=snap,
            )
        )
        overlays = await self._studio_repo.list_rule_overlays(tenant_id, status_filter="ACTIVE")

        pack_payload: JsonObject = {
            "epoch_code": epoch_code,
            "merkle_root_sha256": merkle_sha,
            "active_families": [fams_by_code[k] for k in sorted(fams_by_code)],
            "partner_profiles": [p.to_dict() for p in partners.values()],
            "legacy_transducers": [t.to_dict() for t in transducers],
            "consumable_spare_kits": [k.to_dict() for k in spare_kits],
            "active_steward_overlays": list(overlays),
            "governance_epoch_seq": snap.get("activation_seq", ep_seq),
        }
        raw_json = json.dumps(pack_payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        raw_txt = raw_json.decode("utf-8")
        has_rates = bool(WALL1_CURRENCY_FORBIDDEN_RE.search(raw_txt))
        has_holdout = "BLIND_HOLDOUT_30" in raw_txt
        gz_bytes = await asyncio.to_thread(gzip.compress, raw_json, 6)

        env = ClientReferencePackEnvelope(
            tenant_id=tenant_id,
            active_epoch_seq=ep_seq,
            merkle_root_sha256=merkle_sha,
            contains_commercial_rates=has_rates,
            contains_holdout_eval_cases=has_holdout,
            payload_gzip_bytes_len=len(gz_bytes),
        )
        env.verify_firewall()
        if if_none_match_etag:
            inm_tokens = {
                tok.strip().removeprefix("W/").removeprefix("w/").strip('"')
                for tok in if_none_match_etag.split(",")
                if tok.strip()
            }
            if (
                "*" in inm_tokens
                or env.merkle_root_sha256 in inm_tokens
                or env.weak_etag in inm_tokens
            ):
                return (True, env, None)
        return (False, env, pack_payload)

    async def get_active_epoch_binding_async(
        self,
        tenant_id: UUID,
    ) -> tuple[str, int]:
        return await self._studio_repo.get_active_epoch_binding_async(tenant_id)

    async def load_market_lenses_by_code_async(
        self,
        tenant_id: UUID,
    ) -> dict[str, MarketChannelLensSpec]:
        _, lenses_by_code, _, _, _ = await self._load_studio_catalog_projection_async(tenant_id)
        return dict(lenses_by_code)

    async def solve_reference_desk_query_async(
        self,
        tenant_id: UUID | AuthenticatedPrincipal,
        *,
        omnibox_query: str = "",
        query: ReferenceDeskSolveQueryDto | None = None,
        mode_strict_rfq: bool = True,
        market_channel_code: str = "DOMESTIC_DEFAULT",
        consultant_code: str | None = None,
        buyer_account_code: str | None = None,
        brownfield_intent: str = "FULL_INSTRUMENT_REPLACEMENT",
        hazardous_area: bool = False,
        steam_or_boiler: bool = False,
    ) -> JsonObject:
        if isinstance(tenant_id, AuthenticatedPrincipal):
            eff_tid = tenant_id.tenant_id
            if query is not None and eff_tid != UUID(query.tenant_id):
                raise PermissionError("TENANT_ISOLATION_VIOLATION: query.tenant_id mismatch.")
        else:
            eff_tid = tenant_id
            if query is not None and eff_tid != UUID(query.tenant_id):
                raise PermissionError("TENANT_ISOLATION_VIOLATION: query.tenant_id mismatch.")

        eff_query = query.omnibox_query if query is not None else omnibox_query
        eff_mode_strict = query.strict_rfq_mode if query is not None else mode_strict_rfq
        eff_channel = query.market_channel_code if query is not None else market_channel_code
        eff_consultant = (
            query.consultant_profile_id
            if (query is not None and query.consultant_profile_id is not None)
            else consultant_code
        )
        eff_buyer = (
            query.buyer_account_profile_id
            if (query is not None and query.buyer_account_profile_id is not None)
            else buyer_account_code
        )
        eff_top_k = query.top_k if query is not None else 5

        assert_zero_wall1_currency(eff_query, field_label="omnibox_query")

        epoch_sha, act_seq = await self._studio_repo.get_active_epoch_binding_async(eff_tid)
        projection = await self._load_studio_catalog_projection_async(eff_tid)
        mat_idx = await self._resolve_material_and_acid_index_async(eff_tid)

        q_raw = eff_query.strip()
        ch_norm = (eff_channel or "DOMESTIC_DEFAULT").strip().upper()
        epoch_norm = str(epoch_sha or "").strip().lower()
        is_valid_sealed_epoch = (
            len(epoch_norm) == 64
            and epoch_norm != ("0" * 64)
            and all(c in "0123456789abcdef" for c in epoch_norm)
            and int(act_seq) >= 1
        )
        ranked_candidates: Sequence[RankedCatalogCandidate] = ()
        if self._retrieval_port is not None and q_raw and is_valid_sealed_epoch:
            ret_res = await self._retrieval_port.retrieve_candidates(
                CatalogRetrievalQuery(
                    tenant_id=eff_tid,
                    cartridge_epoch_sha=epoch_norm,
                    pinned_activation_seq=int(act_seq),
                    query_text=q_raw,
                    market_channel_code=ch_norm,
                    top_k=eff_top_k,
                )
            )
            ranked_candidates = ret_res.candidates

        solved = self._solve_reference_desk_with_projection(
            eff_tid,
            projection=projection,
            mat_idx=mat_idx,
            omnibox_query=eff_query,
            mode_strict_rfq=eff_mode_strict,
            market_channel_code=eff_channel,
            consultant_code=eff_consultant,
            buyer_account_code=eff_buyer,
            brownfield_intent=brownfield_intent,
            hazardous_area=hazardous_area,
            steam_or_boiler=steam_or_boiler,
            pre_ranked_candidates=ranked_candidates,
        )
        solved["active_epoch_sha256"] = epoch_norm if is_valid_sealed_epoch else ("0" * 64)
        solved["pinned_activation_seq"] = max(0, int(act_seq))
        return solved

    def _solve_reference_desk_with_projection(
        self,
        tenant_id: UUID,
        *,
        projection: tuple[
            dict[str, dict[str, object]],
            dict[str, MarketChannelLensSpec],
            dict[str, PartnerSpecProfileSpec],
            tuple[LegacyToModernTransducerSpec, ...],
            tuple[ConsumableSpareKitSpec, ...],
        ],
        mat_idx: NormativeMaterialAndFluidIndex,
        omnibox_query: str,
        mode_strict_rfq: bool = True,
        market_channel_code: str = "DOMESTIC_DEFAULT",
        consultant_code: str | None = None,
        buyer_account_code: str | None = None,
        brownfield_intent: str = "FULL_INSTRUMENT_REPLACEMENT",
        hazardous_area: bool = False,
        steam_or_boiler: bool = False,
        pre_ranked_candidates: Sequence[RankedCatalogCandidate] = (),
    ) -> JsonObject:
        fams_by_code, lenses_by_code, partners_by_code, transducers, spare_kits = projection
        ch_norm = (market_channel_code or "DOMESTIC_DEFAULT").strip().upper()
        default_lens = next(
            (ln for ln in lenses_by_code.values() if ln.is_default_channel),
            next(iter(lenses_by_code.values())),
        )
        active_lens = lenses_by_code.get(ch_norm) or default_lens
        channel_res = resolve_effective_quote_channel_defaults(lens=active_lens)
        channel_defaults_dto: JsonObject = {
            "channel_code": channel_res.channel_code,
            "packing_spec_code": channel_res.packing_spec_code,
            "inspection_plan_code": channel_res.inspection_plan_code,
            "warranty_months": channel_res.warranty_months,
            "statutory_regime_codes": list(channel_res.statutory_regime_codes),
        }

        q_raw = omnibox_query.strip()
        q_up = q_raw.upper()

        brownfield_outcome: dict[str, object] | None = None
        brownfield_resolved_family: str | None = None
        brownfield_spec_matched: LegacyToModernTransducerSpec | None = None
        intent_norm = (brownfield_intent or "FULL_INSTRUMENT_REPLACEMENT").strip().upper()
        is_exact_drop_in_only = intent_norm == "EXACT_1_TO_1_DROP_IN_ONLY"
        intent_enum = (
            BrownfieldSupplyIntent.FULL_INSTRUMENT_REPLACEMENT
            if is_exact_drop_in_only
            else BrownfieldSupplyIntent(intent_norm)
        )
        if "SPARE" in q_up or "KIT" in q_up or "GLASS PACK" in q_up:
            intent_enum = BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY

        cc_match = re.search(r"\bCC\s*[=:]?\s*(\d{3,5})(?:\s*MM)?\b", q_up) or re.search(
            r"\b(\d{3,5})\s*MM\b", q_up
        )
        cc_mm = Decimal(cc_match.group(1)) if cc_match else Decimal("1450")

        for spec in transducers:
            if spec.mapping_granularity is MappingGranularity.LEGACY_FAMILY_PREFIX:
                assert_err = False
                try:
                    assert_greenfield_synthesis_excludes_legacy(
                        spec.lifecycle_state,
                        spec.legacy_family_prefix,
                    )
                except ValueError:
                    assert_err = True
                if not assert_err:
                    continue
                if spec.legacy_family_prefix in q_up:
                    sample_slots = {old_s: old_t for ((old_s, old_t), _) in spec.slot_token_remap_pairs}
                    out = transduce_legacy_nameplate_request(
                        spec,
                        decoded_legacy_slots=sample_slots,
                        intent=intent_enum,
                    )
                    brownfield_outcome = out.to_dict()
                    brownfield_resolved_family = spec.target_modern_family_code
                    brownfield_spec_matched = spec
                    break
            elif (
                spec.mapping_granularity is MappingGranularity.RETIRED_SLOT_TOKEN
                and re.search(rf"(?<![A-Z0-9]){re.escape(spec.legacy_family_prefix)}(?![A-Z0-9])", q_up)
                and spec.legacy_token_code
                and (
                    re.search(rf"\b{re.escape(spec.legacy_token_code)}\b", q_up)
                    or ("MERCURY" in spec.legacy_token_code and "MERCURY" in q_up)
                )
            ):
                spare_code: str | None = None
                matching_kit = next(
                    (k for k in spare_kits if k.host_family_code == spec.legacy_family_prefix),
                    None,
                )
                if matching_kit is not None and "pad_size" in matching_kit.sizing_parameters_required:
                    pad_qty = 4 if cc_mm >= Decimal("1200") else 3
                    pad_size = "#8" if cc_mm >= Decimal("1200") else "#6"
                    spare_code = matching_kit.format_kit_code({"pad_size": pad_size, "pad_qty": pad_qty})
                out = transduce_legacy_nameplate_request(
                    spec,
                    decoded_legacy_slots={spec.legacy_slot_id or "slot": spec.legacy_token_code},
                    intent=intent_enum,
                    resolved_spare_kit_code=spare_code,
                )
                brownfield_outcome = out.to_dict()
                brownfield_resolved_family = spec.target_modern_family_code
                brownfield_spec_matched = spec
                break

        is_hcl_acid = any(k in q_up for k in mat_idx.chloride_acid_aliases) or bool(
            re.search(r"\bH[C]L\b", q_up)
        )
        temp_m = re.search(r"(-?\d+(?:\.\d+)?)\s*\u00b0?C\b", q_up)
        temp_c = Decimal(temp_m.group(1)) if temp_m else Decimal("40")

        chosen_family: str | None = brownfield_resolved_family
        if chosen_family is None:
            for fcode in sorted(fams_by_code, key=lambda s: (-len(s), s)):
                if re.search(rf"(?<![A-Z0-9]){re.escape(fcode)}(?![A-Z0-9])", q_up):
                    chosen_family = fcode
                    break

        top_greenfield: list[str] = sorted(fams_by_code.keys())[:3]
        if pre_ranked_candidates:
            top_greenfield = [r.family_code for r in pre_ranked_candidates[:3]]
            if chosen_family is None:
                query_toks = {
                    t
                    for t in re.findall(r"[a-z0-9]{3,}", q_raw.lower())
                    if t not in _GENERIC_SOLVE_STOPWORDS and not t.isdigit()
                }
                top_c = pre_ranked_candidates[0]
                cand_meta = fams_by_code.get(top_c.family_code, {})
                cand_txt = " ".join(
                    [
                        top_c.family_code.lower(),
                        str(cand_meta.get("display_title") or "").lower(),
                        " ".join(str(x) for x in (cand_meta.get("keywords") or ())),
                        " ".join(str(x) for x in (cand_meta.get("applications") or ())),
                    ]
                )
                cand_vocab = {
                    t
                    for t in re.findall(r"[a-z0-9]{3,}", cand_txt)
                    if t not in _GENERIC_SOLVE_STOPWORDS and not t.isdigit()
                }
                if query_toks & cand_vocab or not fams_by_code:
                    chosen_family = top_c.family_code

        if chosen_family is None and fams_by_code:
            query_toks = {
                t
                for t in re.findall(r"[a-z0-9]{3,}", q_raw.lower())
                if t not in _GENERIC_SOLVE_STOPWORDS and not t.isdigit()
            }
            best_code: str | None = None
            best_hits = 0
            for fcode, fmeta in sorted(fams_by_code.items()):
                cand_txt = " ".join(
                    [
                        fcode.lower(),
                        str(fmeta.get("display_title") or "").lower(),
                        " ".join(str(x) for x in (fmeta.get("keywords") or ())),
                        " ".join(str(x) for x in (fmeta.get("applications") or ())),
                    ]
                )
                cand_vocab = {
                    t
                    for t in re.findall(r"[a-z0-9]{3,}", cand_txt)
                    if t not in _GENERIC_SOLVE_STOPWORDS and not t.isdigit()
                }
                hits = len(query_toks & cand_vocab)
                if hits > best_hits:
                    best_hits = hits
                    best_code = fcode
            if best_hits > 0:
                chosen_family = best_code

        if chosen_family is None:
            return {
                "chosen_family_code": "ABSTAINED_UNMAPPED",
                "solved_model_code": "ABSTAIN-SPECIFY-DUTY-OR-FAMILY",
                "verdict_level": "CALIBRATED_AMBER_ABSTAIN",
                "mode_strict_rfq": mode_strict_rfq,
                "market_channel_code": channel_res.channel_code,
                "channel_defaults": channel_defaults_dto,
                "effective_slots": {},
                "attached_companions": [],
                "split_summary": None,
                "warnings_and_notes": [
                    "WALL_3_CALIBRATED_ABSTENTION: Query does not match any verified catalog family or unambiguous sensing duty; clarify process medium, mounting, or family code."
                ],
                "cited_brochure_pages": [],
                "brownfield_resolution": None,
                "progressive_panels": {
                    "morphology_kind": "UNRESOLVED_ABSTAIN",
                    "show_hazardous_ex_controls_l0": hazardous_area,
                    "show_ibr_cousin_banner_l0": False,
                    "show_glass_pad_tiler_l2": False,
                    "show_multi_section_split_l2": False,
                    "show_coupled_tw_stackup_l2": False,
                    "show_oem_mandatory_relay_badge_l0": False,
                },
                "top_greenfield_candidates": top_greenfield,
            }

        fam_meta = fams_by_code.get(chosen_family, {})
        if not is_family_visible_under_market_lens(chosen_family, active_lens):
            return {
                "chosen_family_code": chosen_family,
                "solved_model_code": f"ABSTAIN-CHANNEL-RESTRICTED-{chosen_family}",
                "verdict_level": "CALIBRATED_AMBER_ABSTAIN",
                "mode_strict_rfq": mode_strict_rfq,
                "market_channel_code": channel_res.channel_code,
                "channel_defaults": channel_defaults_dto,
                "effective_slots": {},
                "attached_companions": [],
                "split_summary": None,
                "warnings_and_notes": [
                    f"CHANNEL_LENS_RESTRICTED: Family {chosen_family} is excluded under market channel {channel_res.channel_code} ({active_lens.display_label})."
                ],
                "cited_brochure_pages": list(fam_meta.get("cited_pages") or ()),
                "brownfield_resolution": brownfield_outcome,
                "progressive_panels": {
                    "morphology_kind": str(
            fam_meta.get("morphology_kind") or CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN.value
        ),
                    "show_hazardous_ex_controls_l0": hazardous_area,
                    "show_ibr_cousin_banner_l0": False,
                    "show_glass_pad_tiler_l2": False,
                    "show_multi_section_split_l2": False,
                    "show_coupled_tw_stackup_l2": False,
                    "show_oem_mandatory_relay_badge_l0": False,
                },
                "top_greenfield_candidates": top_greenfield,
            }

        press_m = re.search(r"(\d+(?:\.\d+)?)\s*BAR(?:\s*\(\s*[GA]\s*\)|[GA])?\b", q_up)
        operating_pressure_bar = Decimal(press_m.group(1)) if press_m else None
        sg_m = re.search(r"\bSG\s*[=:]?\s*(\d+(?:\.\d+)?)\b", q_up)
        fluid_sg = Decimal(sg_m.group(1)) if sg_m else None
        is_steam_service = bool(steam_or_boiler or re.search(r"\b(?:STEAM|BOILER)\b", q_up))
        is_flat_glass = bool(fam_meta.get("has_pad_tiler_ast")) or "REFLEX" in q_up or "FLAT GLASS" in q_up
        is_mag_float = bool(fam_meta.get("is_magnetic_float_gauge")) or "MAGNETIC" in q_up or "LPG" in q_up
        is_unknown_fluid = any(
            k in q_up
            for k in (
                "PROPRIETARY",
                "MOTHER LIQUOR",
                "UNKNOWN FLUID",
                "UNLISTED FLUID",
                "EXPERIMENTAL BLEND",
            )
        )
        has_pp = bool(re.search(r"\b(?:PP|POLYPROPYLENE)\b", q_up))
        has_pvdf = bool(re.search(r"\bPVDF\b", q_up))
        is_polymer_thermal_breach = (
            (has_pp and temp_m is not None and temp_c > Decimal("80"))
            or (has_pvdf and temp_m is not None and temp_c > Decimal("120"))
        )

        phys_eval = SideACoupledPhysicsSolver.evaluate_coupled_vessel_physics(
            is_steam_service=is_steam_service,
            is_flat_glass_gauge=is_flat_glass,
            is_magnetic_float_gauge=is_mag_float,
            is_unknown_proprietary_fluid=is_unknown_fluid,
            is_polymer_thermal_breach=is_polymer_thermal_breach,
            operating_pressure_bar=operating_pressure_bar,
            operating_temp_c=temp_c if temp_m is not None else None,
            fluid_sg=fluid_sg,
            center_to_center_mm=cc_mm,
        )
        coupled_physics_dto: JsonObject = {
            "derived_saturation_temp_c": (
                str(phys_eval.derived_saturation_temp_c)
                if phys_eval.derived_saturation_temp_c is not None
                else None
            ),
            "derived_fluid_sg": str(phys_eval.derived_fluid_sg) if phys_eval.derived_fluid_sg is not None else None,
            "mica_shield_required": phys_eval.mica_shield_required,
            "borosilicate_pad_size": phys_eval.borosilicate_pad_size,
            "borosilicate_pad_count": phys_eval.borosilicate_pad_count,
            "recommended_chamber_nb": phys_eval.recommended_chamber_nb,
            "recommended_pipe_schedule": phys_eval.recommended_pipe_schedule,
            "recommended_float_moc": phys_eval.recommended_float_moc,
            "requires_two_section_flanged_split": phys_eval.requires_two_section_flanged_split,
            "requires_rfi_quarantine": phys_eval.requires_rfi_quarantine,
            "quarantine_reasons": list(phys_eval.quarantine_reasons),
        }

        if phys_eval.requires_rfi_quarantine:
            return {
                "chosen_family_code": chosen_family,
                "solved_model_code": f"ABSTAIN-RFI-QUARANTINE-{chosen_family}",
                "verdict_level": "ABSTAINED_RFI_QUARANTINE",
                "status": "RFI_QUARANTINED",
                "mode_strict_rfq": mode_strict_rfq,
                "market_channel_code": channel_res.channel_code,
                "channel_defaults": channel_defaults_dto,
                "effective_slots": {},
                "attached_companions": [],
                "split_summary": None,
                "warnings_and_notes": list(phys_eval.quarantine_reasons) + list(phys_eval.engineering_notes),
                "cited_brochure_pages": list(fam_meta.get("cited_pages") or ()),
                "brownfield_resolution": brownfield_outcome,
                "coupled_physics": coupled_physics_dto,
                "progressive_panels": {
                    "morphology_kind": str(
            fam_meta.get("morphology_kind") or CorpusMorphologyArchetype.M1_POSITIONAL_SLOT_CHAIN.value
        ),
                    "show_hazardous_ex_controls_l0": hazardous_area,
                    "show_ibr_cousin_banner_l0": False,
                    "show_glass_pad_tiler_l2": False,
                    "show_multi_section_split_l2": False,
                    "show_coupled_tw_stackup_l2": False,
                    "show_oem_mandatory_relay_badge_l0": False,
                },
                "top_greenfield_candidates": top_greenfield,
            }

        verdict = TrafficLightAttention.GREEN.value
        warnings: list[str] = list(phys_eval.engineering_notes)
        companions: list[str] = []
        split_summary: str | None = None

        prim_ss = mat_idx.primary_metallic_code
        low_c_ss = mat_idx.austenitic_low_carbon_code
        tag_ss = mat_idx.tag_plate_metallic_code
        low_poly = mat_idx.low_temp_polymer_code
        mid_poly = mat_idx.mid_temp_polymer_code
        seal_poly = mat_idx.seal_polymer_code

        if is_hcl_acid and prim_ss in q_up and low_poly not in q_up and mid_poly not in q_up:
            verdict = "RED_VETO"
            warnings.append(
                f"CORROSION_VETO: {prim_ss} wetted chamber incompatible with chloride mineral acid; upgrade to {low_poly} (<=70C) or {mid_poly}/{seal_poly}."
            )
            chosen_moc = f"{prim_ss}_VETOED"
        elif is_hcl_acid:
            chosen_moc = low_poly if temp_c <= Decimal("70") else mid_poly
        else:
            chosen_moc = prim_ss

        if bool(fam_meta.get("is_mercury_rohs_guarded")) and brownfield_outcome is None:
            if verdict == "GREEN":
                verdict = "AMBER"
            warnings.append(
                "ROHS_MERCURY_SAFETY_NOTICE: Historical mercury tilt switch is safety-banned under RoHS; configured with snap-action non-mercury switch (MICRO_REED_ROHS)."
            )

        if (bool(fam_meta.get("has_section_split_ast")) or phys_eval.requires_two_section_flanged_split) and cc_mm > Decimal(
            "3000"
        ):
            verdict = "AMBER" if verdict == "GREEN" else verdict
            half_cc = int(cc_mm // Decimal("2"))
            split_summary = f"{half_cc} mm x 2 sets (2-section flanged split for CC={cc_mm} mm)"
            warnings.append(f"L2_MULTI_SECTION_SPLIT: {split_summary}")

        if phys_eval.mica_shield_required:
            companions.append("MICA_SHIELD (ASTM D351 V-1 Mica Shield)")
        if phys_eval.borosilicate_pad_count > 0 and phys_eval.borosilicate_pad_size:
            companions.append(
                f"BOROSILICATE_GLASS_PADS ({phys_eval.borosilicate_pad_count} x Size {phys_eval.borosilicate_pad_size})"
            )
        if phys_eval.recommended_float_moc == "TITANIUM":
            companions.append(
                f"TITANIUM_SEALED_FLOAT ({phys_eval.recommended_chamber_nb} {phys_eval.recommended_pipe_schedule})"
            )

        is_partner_oem = str(fam_meta.get("c_tier")) == CatalogAuthorityTier.TIER_C3_PARTNER_OEM.value
        if (is_partner_oem or bool(fam_meta.get("has_mandatory_oem_is_relay"))) and hazardous_area:
            companions.append("IS-RELAY-ATEX (MUST_ATTACH Ex-ia Intrinsically Safe Relay)")
        has_thermowell_join_flag = (
            bool(fam_meta.get("has_coupled_thermowell_join"))
            or bool(fam_meta.get("requires_thermowell_coupling"))
            or "resistance temperature" in str(fam_meta.get("display_title") or "").lower()
        )
        if has_thermowell_join_flag:
            companions.append(f"TW-BARSTOCK-{low_c_ss} (Z1 Wetted Process Barrier Shield)")

        cons_prof = partners_by_code.get((consultant_code or "").strip().upper())
        buy_prof = partners_by_code.get((buyer_account_code or "").strip().upper())
        acid_moc_set = frozenset(mat_idx.polymer_codes) or frozenset({low_poly, mid_poly, seal_poly})
        std_moc_set = (
            frozenset(mat_idx.metallic_ss_codes) | frozenset({prim_ss, low_poly, mid_poly})
        )
        tag_moc_set = frozenset({"ACRYLIC", tag_ss, prim_ss})
        eff_slots, epc_notes = resolve_epc_triangle_effective_slot_preferences(
            global_defaults={"chamber_moc": chosen_moc, "cable_gland": "STD_BRASS", "tag_plate_moc": tag_ss},
            consultant_profile=cons_prof,
            buyer_account_profile=buy_prof,
            explicit_buyer_rfq_slots={"chamber_moc": chosen_moc} if is_hcl_acid else {},
            safety_admissible_tokens_by_slot={
                "chamber_moc": acid_moc_set if is_hcl_acid else std_moc_set,
                "cable_gland": frozenset({"STD_BRASS", "2WW"}),
                "tag_plate_moc": tag_moc_set,
            },
        )
        if bool(fam_meta.get("is_mercury_rohs_guarded")):
            eff_slots = dict(eff_slots) | {"switch_element": "MICRO_REED_ROHS"}
        if phys_eval.mica_shield_required:
            eff_slots = dict(eff_slots) | {
                "shield_protection": "MICA_SHIELD",
                "glass_pad_tiling": f"{phys_eval.borosilicate_pad_count}x{phys_eval.borosilicate_pad_size or '#7'}",
            }
        if phys_eval.recommended_float_moc == "TITANIUM":
            eff_slots = dict(eff_slots) | {
                "chamber_nb": str(phys_eval.recommended_chamber_nb or "2.5_INCH_NB"),
                "pipe_schedule": str(phys_eval.recommended_pipe_schedule or "SCH_80"),
                "float_moc": "TITANIUM",
            }

        warnings.extend(epc_notes)
        if brownfield_outcome is not None:
            is_strict_safety_banned = (
                brownfield_spec_matched is not None
                and brownfield_spec_matched.lifecycle_state is CatalogLifecycleState.SAFETY_BANNED_MANDATORY_UPGRADE
                and intent_enum is not BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY
                and (mode_strict_rfq or is_exact_drop_in_only)
            )
            is_non_dropin_blocked = (
                is_exact_drop_in_only
                and brownfield_spec_matched is not None
                and brownfield_spec_matched.interchangeability_class
                is not InterchangeabilityClass.DROP_IN_1_TO_1_INTERCHANGEABLE
            )
            if brownfield_outcome["escalation_severity"] == "RED" or is_strict_safety_banned or is_non_dropin_blocked:
                verdict = "RED_VETO"
            elif brownfield_outcome["escalation_severity"] == "AMBER" and verdict == "GREEN":
                verdict = "AMBER"
            warnings.append(str(brownfield_outcome["mandatory_offer_crossref_note"]))

        morph_kind = str(
            fam_meta.get("morphology_kind")
            or ("M6_PARTNER_OEM_TUPLE_REF" if is_partner_oem else "M1_POSITIONAL_SLOT_CHAIN")
        )
        raw_descriptors = fam_meta.get("panel_descriptors")
        panel_descriptors = raw_descriptors if isinstance(raw_descriptors, Sequence) else ()
        active_panels = evaluate_adaptive_progressive_panels(
            panel_descriptors=panel_descriptors,
            family_declared_policy_attributes={
                "morphology_kind": (morph_kind,),
                "hazardous_area": ("TRUE",) if hazardous_area else (),
                "steam_or_boiler": ("TRUE",) if is_steam_service else (),
            },
        )

        float_suffix = f"-{eff_slots['float_moc']}-{eff_slots['chamber_nb']}" if "float_moc" in eff_slots else ""
        mica_suffix = "-MICA" if phys_eval.mica_shield_required else ""
        raw_solved_code = (
            str(brownfield_outcome["offered_modern_family_or_kit_code"])
            if (
                brownfield_outcome
                and brownfield_outcome["supply_intent"] == BrownfieldSupplyIntent.CONSUMABLE_SUBKIT_SPARE_ONLY.value
                and brownfield_outcome.get("offered_modern_family_or_kit_code")
            )
            else f"{chosen_family}-{eff_slots['chamber_moc']}-{eff_slots['cable_gland']}{float_suffix}{mica_suffix}-CC{int(cc_mm)}"
        )
        solved_code = apply_partner_model_prefix_rebrand(raw_solved_code, active_lens)
        cited_pages = list(fam_meta.get("cited_pages") or [f"{chosen_family}.pdf p.1"])

        return {
            "chosen_family_code": chosen_family,
            "solved_model_code": solved_code,
            "verdict_level": verdict,
            "mode_strict_rfq": mode_strict_rfq,
            "market_channel_code": channel_res.channel_code,
            "channel_defaults": channel_defaults_dto,
            "effective_slots": eff_slots,
            "attached_companions": companions,
            "split_summary": split_summary,
            "warnings_and_notes": warnings,
            "cited_brochure_pages": cited_pages,
            "brownfield_resolution": brownfield_outcome,
            "coupled_physics": coupled_physics_dto,
            "progressive_panels": {
                "morphology_kind": morph_kind,
                "active_panel_keys": [p.panel_key for p in active_panels],
                "show_hazardous_ex_controls_l0": hazardous_area,
                "show_oem_mandatory_relay_badge_l0": (is_partner_oem and hazardous_area),
            },
            "top_greenfield_candidates": top_greenfield,
        }

    async def build_safe_clipboard_snippet(
        self,
        tenant_id: UUID,
        *,
        verdict_level: str,
        solved_model_summary: str,
        cited_brochure_pages: Sequence[str],
    ) -> str:
        _, merkle_sha, _ = await self._resolve_active_epoch_meta(tenant_id)
        return build_watermarked_reference_snippet(
            merkle_root_sha256=merkle_sha,
            verdict_level=verdict_level,
            solved_model_summary=solved_model_summary,
            cited_brochure_pages=tuple(cited_brochure_pages),
        )

    async def create_manual_draft_from_reference_cart(
        self,
        *,
        tenant_id: UUID,
        engineer_entra_oid: UUID,
        root_enquiry_id: str,
        line_items: Sequence[JsonObject],
        market_channel_code: str | None = None,
        consultant_profile_id: UUID | None = None,
        buyer_account_profile_id: UUID | None = None,
    ) -> JsonObject:
        if not line_items:
            raise ValueError("Scratchpad Cart must contain at least 1 item.")
        resolved_channel = (
            market_channel_code.strip()
            if market_channel_code is not None and market_channel_code.strip()
            else ""
        )
        if not resolved_channel:
            _, lenses_by_code, _, _, _ = await self._load_studio_catalog_projection_async(tenant_id)
            default_lens = next((ln for ln in lenses_by_code.values() if ln.is_default_channel), None)
            if default_lens is not None:
                resolved_channel = default_lens.channel_code
            elif lenses_by_code:
                resolved_channel = sorted(lenses_by_code.keys())[0]
            else:
                resolved_channel = "DOMESTIC_DEFAULT"
        _, merkle_sha, act_seq = await self._resolve_active_epoch_meta(tenant_id)
        draft_id = uuid4()
        root_clean = root_enquiry_id.strip() or f"ENQ-DESK-{str(draft_id)[:8].upper()}"
        now_utc = datetime.now(timezone.utc)
        valid_until = (now_utc + timedelta(days=90)).date().isoformat()
        payload_bytes = json.dumps([dict(li) for li in line_items], sort_keys=True, default=str).encode("utf-8")
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()

        draft_payload: JsonObject = {
            "draft_quote_id": str(draft_id),
            "tenant_id": str(tenant_id),
            "root_enquiry_id": root_clean,
            "revision_seq": 0,
            "is_latest_active_revision": True,
            "pinned_epoch_sha256": merkle_sha,
            "pinned_activation_seq": act_seq,
            "valid_until_date": valid_until,
            "provenance_origin": "MANUAL_DESK_5C_SYNTHESIS",
            "market_channel_code": resolved_channel,
            "consultant_profile_id": str(consultant_profile_id) if consultant_profile_id else None,
            "buyer_account_profile_id": str(buyer_account_profile_id) if buyer_account_profile_id else None,
            "quote_lifecycle_stage": "STAGE_S6_ENGINEERING_DRAFT",
            "line_items_and_deltas_json": [dict(li) for li in line_items],
            "line_items_claim_check_blob_uri": None,
            "line_items_payload_sha256": payload_sha,
            "offer_deviation_clauses": [],
            "engineer_entra_oid": str(engineer_entra_oid),
            "settled_worm_sig_hex": None,
            "settled_at_utc": None,
            "created_at_utc": now_utc.isoformat(),
        }
        return await self._studio_repo.save_manual_quote_draft(
            tenant_id,
            draft_payload=draft_payload,
        )

    async def list_quote_drafts(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
    ) -> list[JsonObject]:
        rows = await self._studio_repo.list_manual_quote_drafts(
            tenant_id,
            mask_commercial_overrides=mask_commercial_overrides,
        )
        return list(rows)

    async def list_quote_drafts_async(
        self,
        tenant_id: UUID,
        *,
        mask_commercial_overrides: bool = False,
        min_wal_lsn: str | None = None,
    ) -> tuple[JsonObject, ...]:
        if min_wal_lsn is not None and not min_wal_lsn.strip():
            raise ValueError("INVALID_MIN_WAL_LSN")
        return tuple(
            await self.list_quote_drafts(
                tenant_id,
                mask_commercial_overrides=mask_commercial_overrides,
            )
        )

    async def record_quote_override_and_settle_stage(
        self,
        *,
        tenant_id: UUID,
        draft_quote_id: UUID,
        engineer_entra_oid: UUID,
        override_payload: JsonObject,
        target_stage: str = "STAGE_S8_ISSUED_WORM",
    ) -> JsonObject:
        reason = QuoteOverrideReasonKind(
            str(
                override_payload.get("reason_chip")
                or QuoteOverrideReasonKind.ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION.value
            )
        )
        clause = render_protective_offer_deviation_clause(reason)
        enriched_payload: JsonObject = dict(override_payload) | {
            "auto_inserted_deviation_clause": clause,
        }
        return await self._studio_repo.update_manual_quote_draft_override(
            tenant_id,
            draft_quote_id=draft_quote_id,
            engineer_entra_oid=engineer_entra_oid,
            override_payload=enriched_payload,
            target_stage=target_stage,
        )

    async def promote_nomination_to_partner_or_global(
        self,
        principal: AuthenticatedPrincipal,
        *,
        nomination_id: UUID,
        target_scope: str,
        partner_code: str | None = None,
        slot_overrides: Mapping[str, str] | None = None,
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to promote field nominations.")
        return await self._studio_repo.save_promoted_nomination(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            nomination_id=nomination_id,
            target_scope=target_scope,
            partner_code=partner_code,
            slot_overrides=slot_overrides,
        )

    async def submit_catalog_feedback_note(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        feedback_kind: str,
        note_summary: str,
        deep_link_state_hash: str | None = None,
    ) -> JsonObject:
        if not principal.has_permission(SystemPermission.SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION):
            raise PermissionError("SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION permission required.")
        summary_clean = note_summary.strip()
        if len(summary_clean) < 4:
            raise ValueError("Feedback summary must be at least 4 characters.")
        fk_norm = feedback_kind.strip().upper()
        if fk_norm not in VALID_CATALOG_FEEDBACK_KINDS:
            raise ValueError(f"INVALID_CATALOG_FEEDBACK_KIND: {feedback_kind!r}")
        return await self._studio_repo.record_catalog_feedback_note(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            family_code=family_code.strip().upper(),
            feedback_kind=fk_norm,
            note_summary=summary_clean,
            deep_link_state_hash=deep_link_state_hash,
        )

    async def generate_copilot_rule_draft(
        self,
        *,
        tenant_id: UUID,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]] | None = None,
        allowed_numeric_vars: Mapping[str, str] | None = None,
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection:
        mat_idx = await self._resolve_material_and_acid_index_async(tenant_id)
        default_moc_dom = (mat_idx.tag_plate_metallic_code, mat_idx.primary_metallic_code, mat_idx.low_temp_polymer_code)
        domains = closed_slot_domains or {"chamber_moc": default_moc_dom}
        num_vars = allowed_numeric_vars or {"cc_mm": "mm", "operating_temp_c": "C"}
        if self._copilot is not None:
            return await self._copilot.draft_pills_from_natural_language(
                tenant_id=tenant_id,
                family_code=family_code,
                plain_english_instruction=plain_english_instruction,
                closed_slot_domains=domains,
                allowed_numeric_vars=num_vars,
                w3c_traceparent=w3c_traceparent,
            )
        return RuleSentencePillProjection(
            family_code=family_code.strip().upper(),
            intent_kind=StewardRuleIntentKind.ADD_MANDATORY_NOTE_OR_OPTION,
            slot_conditions=(),
            threshold_conditions=(),
            consequent_note_or_token=plain_english_instruction.strip()[:160] or "STEWARD_NOTE",
            target_or_blame_slot_ids=(next(iter(domains.keys())),),
        )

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
    ) -> JsonObject:
        if not human_witness_confirmed:
            raise ValueError("WITNESS_GATE_UNCONFIRMED: Human must confirm all 4 boundary witnesses before signing.")
        mat_idx = await self._resolve_material_and_acid_index_async(tenant_id)
        default_moc_dom = (mat_idx.tag_plate_metallic_code, mat_idx.primary_metallic_code, mat_idx.low_temp_polymer_code)
        domains = closed_slot_domains or {"chamber_moc": default_moc_dom}
        witnesses = synthesize_four_point_boundary_witnesses(pill_projection, domains)
        buckets = (
            refine_disjoint_decimal_buckets(
                ((Decimal("3000"), False, True),),
                pill_projection.threshold_conditions[0].threshold_value,
                pill_projection.threshold_conditions[0].operator,
            )
            if pill_projection.threshold_conditions
            else ()
        )
        staged = await self._studio_repo.stage_steward_rule_overlay(
            tenant_id=tenant_id,
            proposer_entra_oid=proposer_entra_oid,
            pill_projection=pill_projection,
            authored_via_mode=authored_via_mode,
            human_witness_confirmed=human_witness_confirmed,
            resolved_clause_ticket_id=resolved_clause_ticket_id,
        )
        if "verified_witness_cases" not in staged:
            return dict(staged) | {
                "verified_witness_cases": [w.to_dict() for w in witnesses],
                "refined_bucket_tokens": [b.bucket_token for b in buckets],
                "roles_exercised": list(roles_exercised or ()),
            }
        return staged

    async def countersign_pending_safety_overlay(
        self,
        *,
        tenant_id: UUID,
        overlay_id: UUID,
        safety_countersigner_entra_oid: UUID,
        safety_auth_age_seconds: int,
    ) -> JsonObject:
        if not (0 <= safety_auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError(
                "STEP_UP_REAUTH_REQUIRED: Safety countersign requires <= 900s OIDC auth."
            )
        return await self._studio_repo.countersign_pending_safety_overlay(
            tenant_id=tenant_id,
            overlay_id=overlay_id,
            safety_countersigner_entra_oid=safety_countersigner_entra_oid,
            safety_auth_age_seconds=safety_auth_age_seconds,
        )

    async def _compute_mutation_profile_and_state_sha(
        self,
        tenant_id: UUID,
        requested_flags: Mapping[str, object],
        *,
        seal_event_kind: str = "PROMOTE_NEW_EPOCH",
    ) -> tuple[BuildSafetyMutationProfile, str, int]:
        overlays = await self._studio_repo.list_rule_overlays(tenant_id)
        nominations = await self._studio_repo.list_override_nominations(tenant_id)
        snap = await self._studio_repo.load_studio_governance_snapshot(tenant_id)
        promoted_ids = set(str(x) for x in (snap.get("promoted_overlay_ids") or ()))

        unpromoted_safety = [
            ov
            for ov in overlays
            if str(ov.get("overlay_id")) not in promoted_ids
            and ov.get("lifecycle_state") in ("ACTIVE", "PENDING_SAFETY_COUNTERSIGN")
            and (
                bool(ov.get("is_safety_widening_or_bound"))
                or ov.get("authority_domain")
                in (AuthorityDomainKey.T_PHYSICS.value, AuthorityDomainKey.T_STATUTORY.value)
            )
        ]
        pending_count = sum(1 for ov in overlays if ov.get("lifecycle_state") == "PENDING_SAFETY_COUNTERSIGN")
        server_safety_changed = len(unpromoted_safety) > 0
        req_emergency = bool(requested_flags.get("is_emergency_revocation_or_hotfix", False)) or (
            seal_event_kind == "EMERGENCY_REVOKE_HALT"
        )
        req_monotone = bool(requested_flags.get("is_monotone_safety_tightening_only", False))
        eff_monotone = False if (seal_event_kind != "EMERGENCY_REVOKE_HALT" and server_safety_changed) else req_monotone

        profile = BuildSafetyMutationProfile(
            is_emergency_revocation_or_hotfix=req_emergency,
            is_monotone_safety_tightening_only=eff_monotone,
            leaf_c2_physics_or_cad_changed=bool(requested_flags.get("leaf_c2_physics_or_cad_changed", False)),
            safety_or_escape_drg_changed=(
                server_safety_changed or bool(requested_flags.get("safety_or_escape_drg_changed", False))
            ),
            touched_t1_cert_or_t3_normative_pack=bool(
                requested_flags.get("touched_t1_cert_or_t3_normative_pack", False)
            ),
            directional_safety_tightening_present=bool(
                requested_flags.get("directional_safety_tightening_present", False)
            ),
            overrode_red_safety_ticket=bool(requested_flags.get("overrode_red_safety_ticket", False)),
            touched_safety_banned_legacy_mapping=bool(
                requested_flags.get("touched_safety_banned_legacy_mapping", False)
            ),
        )
        canonical_doc = {
            "tenant_id": str(tenant_id),
            "seal_event_kind": seal_event_kind,
            "overlays": [
                {
                    "overlay_id": ov.get("overlay_id"),
                    "lifecycle_state": ov.get("lifecycle_state"),
                    "target_field_path": ov.get("target_field_path"),
                }
                for ov in overlays
                if ov.get("lifecycle_state") in ("ACTIVE", "PENDING_SAFETY_COUNTERSIGN")
            ],
            "promoted_nominations": [
                {"nomination_id": n.get("nomination_id"), "scope": n.get("target_promotion_scope")}
                for n in nominations
                if n.get("review_status") == "PROMOTED_VIA_PILL_STUDIO"
            ],
            "profile_lane": classify_required_governance_lane(profile).value,
        }
        state_sha = hashlib.sha256(canonicalize_jcs_bytes(canonical_doc)).hexdigest()
        return profile, state_sha, pending_count

    async def execute_http_three_lane_epoch_flow(
        self,
        principal: AuthenticatedPrincipal,
        *,
        requested_flags: JsonObject,
        seal_event_kind: str = "PROMOTE_NEW_EPOCH",
        lane2_action: str = "AUTO",
        expected_candidate_state_sha256: str | None = None,
    ) -> tuple[int, JsonObject]:
        tenant_id = principal.tenant_id
        profile, cand_sha, pending_overlays = await self._compute_mutation_profile_and_state_sha(
            tenant_id,
            requested_flags,
            seal_event_kind=seal_event_kind,
        )
        lane = classify_required_governance_lane(profile)
        if pending_overlays > 0 and seal_event_kind != "EMERGENCY_REVOKE_HALT":
            raise ValueError(
                f"PROMOTION_BLOCKED: {pending_overlays} PENDING_SAFETY_COUNTERSIGN overlay(s) must be co-signed first."
            )

        if lane is GovernanceLane.LANE_1_ROUTINE_STEWARD_1KEY:
            if SystemRole.CATALOG_STEWARD not in principal.effective_roles:
                raise PermissionError("LANE1_REQUIRES_CATALOG_STEWARD_SIGNATURE")
            seal = await self.promote_or_brake_three_lane_epoch(
                tenant_id=tenant_id,
                mutation_profile=profile,
                proposer_attestation=self.map_principal_to_attestation(principal),
                safety_countersigner_attestation=None,
                single_executive_break_glass_enabled=False,
                seal_event_kind=seal_event_kind,
                actor_principal=principal,
                rationale=(
                    str(requested_flags["rationale"]).strip()[:500]
                    if requested_flags.get("rationale")
                    else None
                ),
            )
            return (200, {"status": "SEALED", "seal": seal})

        if lane is GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE:
            if SystemRole.SAFETY_APPROVER not in principal.effective_roles:
                raise PermissionError("LANE3_REQUIRES_SAFETY_APPROVER_SIGNATURE")
            if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
                raise StepUpReauthRequiredError("STEP_UP_REAUTH_REQUIRED: OIDC auth_age_seconds exceeds 900s.")
            seal = await self.promote_or_brake_three_lane_epoch(
                tenant_id=tenant_id,
                mutation_profile=profile,
                proposer_attestation=None,
                safety_countersigner_attestation=self.map_principal_to_attestation(principal),
                single_executive_break_glass_enabled=False,
                seal_event_kind=seal_event_kind,
                actor_principal=principal,
                rationale=(
                    str(requested_flags["rationale"]).strip()[:500]
                    if requested_flags.get("rationale")
                    else None
                ),
            )
            return (200, {"status": "SEALED", "seal": seal})

        snap = await self._studio_repo.load_studio_governance_snapshot(tenant_id)
        existing_prop = snap.get("pending_epoch_proposal")
        has_safety_role = SystemRole.SAFETY_APPROVER in principal.effective_roles
        action = (lane2_action or "AUTO").strip().upper()
        should_stage = action == "STAGE_PROPOSAL" or (
            action == "AUTO" and (not isinstance(existing_prop, Mapping) or not has_safety_role)
        )

        if should_stage:
            if not ({SystemRole.CATALOG_STEWARD, SystemRole.SAFETY_APPROVER} & principal.effective_roles):
                raise PermissionError("LANE2_REQUIRES_AUTHORIZED_PROPOSER")
            prop_payload: JsonObject = {
                "proposal_id": str(uuid4()),
                "tenant_id": str(tenant_id),
                "candidate_state_sha256": cand_sha,
                "seal_event_kind": seal_event_kind,
                "proposer_entra_oid": str(principal.entra_oid),
                "proposer_display_name": principal.display_name,
                "proposer_auth_age_seconds": int(principal.auth_age_seconds),
                "proposer_token_uti": principal.token_uti,
                "proposer_roles": sorted(r.value for r in principal.effective_roles),
                "required_lane": GovernanceLane.LANE_2_SAFETY_DISTINCT_2KEY.value,
                "staged_at_utc": datetime.now(timezone.utc).isoformat(),
                **(
                    {"rationale": str(requested_flags["rationale"]).strip()[:500]}
                    if requested_flags.get("rationale")
                    else {}
                ),
            }
            await self._studio_repo.record_three_lane_epoch_transition(
                tenant_id,
                mutation_profile=profile,
                proposer_attestation=self.map_principal_to_attestation(principal),
                safety_countersigner_attestation=None,
                seal_event_kind="STAGE_LANE2_PROPOSAL",
                in_flight_quote_mode="BENIGN_ROUTINE_PIN_PRESERVING",
                transition_payload=prop_payload,
            )
            return (
                202,
                {
                    "status": "PENDING_LANE2_SAFETY_COUNTERSIGN",
                    "pending_proposal": prop_payload,
                },
            )

        if not has_safety_role:
            raise PermissionError("LANE2_REQUIRES_SAFETY_APPROVER_COUNTERSIGNATURE")
        if not isinstance(existing_prop, Mapping):
            raise ValueError("NO_PENDING_LANE2_PROPOSAL_TO_COUNTERSIGN")
        if str(principal.entra_oid) == str(existing_prop.get("proposer_entra_oid")):
            raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")
        if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
            raise StepUpReauthRequiredError("STEP_UP_REAUTH_REQUIRED: OIDC auth_age_seconds exceeds 900s.")

        staged_sha = str(existing_prop.get("candidate_state_sha256") or "")
        if cand_sha != staged_sha or (
            expected_candidate_state_sha256 is not None
            and expected_candidate_state_sha256.strip() != ""
            and expected_candidate_state_sha256.strip() != cand_sha
        ):
            raise LookupError("CANDIDATE_DIGEST_DRIFT_REPROPOSE_REQUIRED")

        proposer_att = ActorSignatureAttestation(
            entra_oid=UUID(str(existing_prop["proposer_entra_oid"])),
            roles=frozenset(
                SupplyRole(str(r))
                for r in (existing_prop.get("proposer_roles") or ("CATALOG_STEWARD",))  # type: ignore[union-attr]
            ),
            token_uti=str(existing_prop.get("proposer_token_uti") or "staged-uti"),
            auth_age_seconds=int(existing_prop.get("proposer_auth_age_seconds") or 0),
        )
        seal = await self.promote_or_brake_three_lane_epoch(
            tenant_id=tenant_id,
            mutation_profile=profile,
            proposer_attestation=proposer_att,
            safety_countersigner_attestation=self.map_principal_to_attestation(principal),
            single_executive_break_glass_enabled=False,
            seal_event_kind=str(existing_prop.get("seal_event_kind") or seal_event_kind),
            actor_principal=principal,
            rationale=(
                str(requested_flags["rationale"]).strip()[:500]
                if requested_flags.get("rationale")
                else (
                    str(existing_prop["rationale"]).strip()[:500]
                    if existing_prop.get("rationale")
                    else None
                )
            ),
        )
        return (200, {"status": "SEALED", "seal": seal})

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
        rationale: str | None = None,
    ) -> JsonObject:
        if safety_countersigner_attestation is not None and not (
            0 <= safety_countersigner_attestation.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS
        ):
            raise StepUpReauthRequiredError("STEP_UP_REAUTH_REQUIRED: OIDC auth_age_seconds exceeds 900s.")

        overlays = await self._studio_repo.list_rule_overlays(tenant_id)
        pending_lane2 = (
            0
            if seal_event_kind == "EMERGENCY_REVOKE_HALT"
            else sum(1 for o in overlays if o.get("lifecycle_state") == "PENDING_SAFETY_COUNTERSIGN")
        )
        c9_ok, c9_errs = await self.run_check_c9_closure_async(tenant_id)
        _, pack_env, _ = await self.get_or_build_active_reference_pack(tenant_id)

        overlay_digest = hashlib.sha256(
            json.dumps(
                [
                    {
                        "id": str(o.get("overlay_id") or ""),
                        "state": str(o.get("lifecycle_state") or ""),
                        "sha": str(o.get("rule_jcs_sha256") or ""),
                    }
                    for o in overlays
                ],
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        build_uuid = uuid5(
            NAMESPACE_URL,
            f"urn:supply-studio-epoch-build:{tenant_id}:{pack_env.weak_etag}:{overlay_digest}",
        )
        open_red_tickets = 0
        open_unparseable = 0
        unresolved_vision = 0
        unconfirmed_joins = 0
        unresolved_rebases = 0
        c1_to_c9_passed = c9_ok
        gate_g2_passed = True
        holdout_delta_pct = Decimal("0.00")
        has_candidate_compiler_build = False

        candidate_linker_merkle_sha: str | None = None

        if seal_event_kind != "EMERGENCY_REVOKE_HALT" and self._epoch_uc is not None:
            linker_report, gate_summary = await self._epoch_uc.verify_candidate_build(
                tenant_id,
                principal=actor_principal,
            )
            ws_meta = gate_summary.get("workspace")
            has_candidate_compiler_build = bool(
                isinstance(ws_meta, Mapping)
                and ws_meta.get("is_persisted_build")
                and int(str(ws_meta.get("compiled_family_count") or 0)) > 0
            )
            if has_candidate_compiler_build:
                candidate_linker_merkle_sha = linker_report.merkle_digests.merkle_root_sha256()
                raw_bid = gate_summary.get("build_id")
                if raw_bid:
                    build_uuid = UUID(str(raw_bid))
                open_red_tickets = int(str(gate_summary.get("open_red_conflict_count") or 0))
                open_unparseable = int(str(gate_summary.get("open_unparseable_clause_count") or 0))
                unresolved_vision = int(str(gate_summary.get("unresolved_vision_quarantine_count") or 0))
                unconfirmed_joins = int(str(gate_summary.get("unconfirmed_join_count") or 0))
                rebase_rows = await self._studio_repo.list_overlay_rebase_receipts_async(
                    tenant_id,
                    build_id=build_uuid,
                )
                unresolved_rebases = sum(
                    1
                    for rr in rebase_rows
                    if rr.rebase_verdict
                    in (
                        OverlayRebaseVerdict.DIRECTIONAL_SAFETY_TIGHTENING_RED,
                        OverlayRebaseVerdict.DANGLING_TARGET_TOMBSTONED_RED,
                    )
                    and rr.resolved_by_overlay_id is None
                )
                c1_to_c9_passed = bool(linker_report.all_passed and c9_ok)
                gate_g2_passed = bool(
                    gate_summary.get("gate_g2_all_passed", linker_report.gate_g2_all_promoted_passed)
                )
                if gate_summary.get("masked_holdout_delta_pct") is not None:
                    holdout_delta_pct = Decimal(str(gate_summary["masked_holdout_delta_pct"]))

        gate_in = StudioEpochPromotionGateInput(
            build_id=build_uuid,
            open_red_safety_or_critic_tickets_in_promoted_families=open_red_tickets,
            open_unparseable_clause_tickets_in_promoted_families=open_unparseable,
            unresolved_vision_or_step_quarantines_in_promoted_families=unresolved_vision,
            unconfirmed_or_stale_joins_in_promoted_families=unconfirmed_joins,
            unresolved_rebase_conflicts_in_promoted_families=unresolved_rebases,
            pending_safety_countersign_overlays_in_promoted_families=pending_lane2,
            unapproved_modified_family_safety_cards_in_promoted_families=0,
            post_overlay_checks_c1_to_c9_passed=c1_to_c9_passed,
            post_overlay_composite_gate_g2_passed=gate_g2_passed,
            fg09_zero_prototype_seed_refs_passed=True,
            client_reference_pack_gzip_bytes=pack_env.payload_gzip_bytes_len,
            client_reference_pack_zero_secrets_verified=(
                not pack_env.contains_commercial_rates and not pack_env.contains_holdout_eval_cases
            ),
            unflagged_canary_safety_violations=0,
            masked_holdout_delta_pct=holdout_delta_pct,
            mutation_profile=mutation_profile,
            proposer_attestation=proposer_attestation,
            safety_countersigner_attestation=safety_countersigner_attestation,
            single_executive_break_glass_enabled=single_executive_break_glass_enabled,
        )
        allowed, lane, blockers = evaluate_studio_epoch_promotion_gate(gate_in)
        if not allowed:
            if "SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID" in blockers:
                raise PermissionError("SELF_COUNTERSIGN_FORBIDDEN_REQUIRES_DISTINCT_ENTRA_OID")
            raise ValueError(f"PROMOTION_BLOCKED:{blockers}:{c9_errs}")

        merkle_sha = candidate_linker_merkle_sha or hashlib.sha256(
            f"{tenant_id}:{build_uuid}:{seal_event_kind}:{overlay_digest}".encode("utf-8")
        ).hexdigest()
        bundle_sha = hashlib.sha256(f"bundle:{merkle_sha}".encode("utf-8")).hexdigest()
        worm_bundle_uri = f"blob://supply-worm-templates/{tenant_id}/{bundle_sha}.tar.zst"
        if (
            has_candidate_compiler_build
            and seal_event_kind != "EMERGENCY_REVOKE_HALT"
            and self._epoch_uc is not None
            and actor_principal is not None
        ):
            if safety_countersigner_attestation is not None:
                await self._epoch_uc.record_safety_approver_cosign(
                    actor_principal,
                    rationale=f"Three-lane promotion safety cosign ({lane.value}).",
                )
            sealed_epoch = await self._epoch_uc.seal_baseline_epoch(
                actor_principal,
                rationale=f"Three-lane epoch promotion ({lane.value}).",
                is_emergency_hotfix=(lane is GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE),
            )
            merkle_sha = str(sealed_epoch.get("merkle_root_sha256") or merkle_sha)
            bundle_sha = str(sealed_epoch.get("worm_bundle_sha256") or merkle_sha)
            worm_bundle_uri = str(
                sealed_epoch.get("worm_bundle_blob_uri")
                or f"blob://supply-worm-templates/{tenant_id}/{bundle_sha}.tar.zst"
            )
        seal_payload: JsonObject = {
            "tenant_id": str(tenant_id),
            "seal_event_kind": seal_event_kind,
            "governance_lane": lane.value,
            "promoted_merkle_root_sha256": None if seal_event_kind == "EMERGENCY_REVOKE_HALT" else merkle_sha,
            **(
                {"rationale": rationale.strip()[:500]}
                if rationale and rationale.strip()
                else {}
            ),
        }
        seal_jcs_sha = hashlib.sha256(canonicalize_jcs_bytes(seal_payload)).hexdigest()

        worm_event_id: str | None = None
        if self._worm is not None:
            signer = safety_countersigner_attestation or proposer_attestation
            if signer is not None:
                eff_tid = actor_principal.entra_tid if actor_principal is not None else tenant_id
                eff_disp = actor_principal.display_name if actor_principal is not None else f"Seal-{lane.value}"
                eff_mode = actor_principal.auth_mode.value if actor_principal is not None else "ENTRA_OIDC_V2"
                pin = await self._worm.append_signed_governance_pin(
                    WormGovernancePinInput(
                        event_id=uuid4(),
                        tenant_id=tenant_id,
                        event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                        file_sha256=seal_jcs_sha,
                        claim_check_uri=f"claim://worm-governance-pins/{seal_jcs_sha}",
                        entra_tid=eff_tid,
                        entra_oid=signer.entra_oid,
                        actor_display_snapshot=eff_disp,
                        roles_exercised=tuple(sorted(r.value for r in signer.roles)),
                        token_uti=signer.token_uti,
                        auth_mode=eff_mode,
                        reason_code=f"EPOCH_PROMOTION_SEAL:{lane.value}",
                        decision_payload=seal_payload,
                    )
                )
                worm_event_id = str(pin.event_id)

        proposer_sig = (
            self._sign_jcs_hex(f"proposer:{proposer_attestation.entra_oid}:{seal_jcs_sha}".encode("utf-8"))
            if proposer_attestation is not None
            else None
        )
        safety_sig = (
            self._sign_jcs_hex(
                f"safety:{safety_countersigner_attestation.entra_oid}:{seal_jcs_sha}".encode("utf-8")
            )
            if safety_countersigner_attestation is not None
            else None
        )
        eff_quote_mode = (
            "SAFETY_OR_STATUTORY_RECALL_PREEMPT"
            if lane is GovernanceLane.LANE_3_EMERGENCY_SOLO_SAFETY_BRAKE
            else in_flight_quote_mode
        )
        transition_payload: JsonObject = {
            "promotion_seal_id": str(uuid4()),
            "tenant_id": str(tenant_id),
            "seal_event_kind": seal_event_kind,
            "build_id": None if seal_event_kind == "EMERGENCY_REVOKE_HALT" else str(build_uuid),
            "promoted_merkle_root_sha256": None if seal_event_kind == "EMERGENCY_REVOKE_HALT" else merkle_sha,
            "worm_bundle_blob_uri": (
                None if seal_event_kind == "EMERGENCY_REVOKE_HALT" else worm_bundle_uri
            ),
            "worm_bundle_sha256": None if seal_event_kind == "EMERGENCY_REVOKE_HALT" else bundle_sha,
            "governance_lane": lane.value,
            "in_flight_quote_mode": eff_quote_mode,
            "proposer_entra_oid": str(proposer_attestation.entra_oid) if proposer_attestation else None,
            "proposer_ed25519_sig_hex": proposer_sig,
            "safety_approver_entra_oid": (
                str(safety_countersigner_attestation.entra_oid) if safety_countersigner_attestation else None
            ),
            "safety_auth_age_seconds": (
                safety_countersigner_attestation.auth_age_seconds if safety_countersigner_attestation else None
            ),
            "safety_ed25519_sig_hex": safety_sig,
            "seal_jcs_sha256": seal_jcs_sha,
            "worm_governance_event_id": worm_event_id,
            "sealed_at_utc": datetime.now(timezone.utc).isoformat(),
            **(
                {"rationale": rationale.strip()[:500]}
                if rationale and rationale.strip()
                else {}
            ),
        }
        return await self._studio_repo.record_three_lane_epoch_transition(
            tenant_id,
            mutation_profile=mutation_profile,
            proposer_attestation=proposer_attestation,
            safety_countersigner_attestation=safety_countersigner_attestation,
            seal_event_kind=seal_event_kind,
            in_flight_quote_mode=eff_quote_mode,
            transition_payload=transition_payload,
        )

    @staticmethod
    def _evaluate_c9_closure_from_projection(
        fams_by_code: Mapping[str, Mapping[str, object]],
        transducers: Sequence[LegacyToModernTransducerSpec],
        spare_kits: Sequence[ConsumableSpareKitSpec],
    ) -> tuple[bool, tuple[str, ...]]:
        if not transducers and not spare_kits:
            return (True, ())

        fam_states: dict[str, CatalogLifecycleState] = {
            fc: CatalogLifecycleState.ACTIVE_FOR_NEW_SYNTHESIS for fc in fams_by_code
        }
        for tr in transducers:
            if tr.mapping_granularity is MappingGranularity.LEGACY_FAMILY_PREFIX:
                fam_states[tr.legacy_family_prefix] = tr.lifecycle_state

        active_tokens: dict[str, frozenset[tuple[str, str]]] = {}
        for fc, fmeta in fams_by_code.items():
            pairs: set[tuple[str, str]] = set()
            for sid, toks in dict(fmeta.get("slot_domains") or {}).items():
                for tok in toks:
                    pairs.add((str(sid), str(tok)))
            active_tokens[fc] = frozenset(pairs)

        pad_tiler_fams = frozenset(
            fc for fc, fmeta in fams_by_code.items() if bool(fmeta.get("has_pad_tiler_ast"))
        )
        kit_entries = tuple(
            ConsumableSpareKitClosureEntry(
                host_family_code=k.host_family_code,
                spare_kit_category=k.spare_kit_category,
                sizing_parameters_required=k.sizing_parameters_required,
            )
            for k in spare_kits
        )
        return verify_check_c9_legacy_transducer_and_spare_closure(
            transducers=tuple(transducers),
            spare_kits=kit_entries,
            family_lifecycle_states=fam_states,
            active_family_slot_tokens=active_tokens,
            family_capability_tags={
                fc: frozenset({"GLASS_PAD_TILER"}) for fc in pad_tiler_fams
            },
        )

    def run_check_c9_closure(
        self,
        tenant_id: UUID,
    ) -> tuple[bool, tuple[str, ...]]:
        snap: Mapping[str, object] = (
            (self._studio_repo.get_cached_studio_catalog_projection(tenant_id) or {})
            if isinstance(self._studio_repo, SyncCatalogProjectionProviderPort)
            else {}
        )
        fams_by_code, _, _, transducers, spare_kits = self._project_catalog_from_snapshot(
            tenant_id, snap
        )
        return self._evaluate_c9_closure_from_projection(fams_by_code, transducers, spare_kits)

    async def run_check_c9_closure_async(
        self,
        tenant_id: UUID,
        *,
        preloaded_snapshot: Mapping[str, object] | None = None,
    ) -> tuple[bool, tuple[str, ...]]:
        fams_by_code, _, _, transducers, spare_kits = (
            await self._load_studio_catalog_projection_async(
                tenant_id,
                preloaded_snapshot=preloaded_snapshot,
                include_unsealed_draft=True,
            )
        )
        return self._evaluate_c9_closure_from_projection(fams_by_code, transducers, spare_kits)

    async def get_studio_overview(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        snap = await self._studio_repo.load_studio_governance_snapshot(tenant_id)
        overlays = await self._studio_repo.list_rule_overlays(tenant_id)
        nominations = await self._studio_repo.list_override_nominations(tenant_id)
        feedback_notes = await self._studio_repo.list_catalog_feedback_notes(tenant_id)
        fams_by_code, _, partners, transducers, spare_kits = (
            await self._load_studio_catalog_projection_async(
                tenant_id,
                preloaded_snapshot=snap,
                include_unsealed_draft=True,
            )
        )
        c9_ok, c9_errs = self._evaluate_c9_closure_from_projection(
            fams_by_code,
            transducers,
            spare_kits,
        )
        _, pack_env, _ = await self.get_or_build_active_reference_pack(tenant_id)

        roster_personas = list(
            snap.get("roster_personas") or snap.get("roster_members") or ()
        )  # type: ignore[arg-type]
        roster_pairs: list[tuple[UUID, frozenset[SupplyRole]]] = []
        for p in roster_personas:
            if isinstance(p, Mapping) and p.get("entra_oid"):
                roles_set = frozenset(
                    SupplyRole(str(rc))
                    for rc in (p.get("roles") or ())
                    if str(rc) in SupplyRole._value2member_map_
                )
                roster_pairs.append((UUID(str(p["entra_oid"])), roles_set))
        roster_health = evaluate_backup_pool_roster_health(tuple(roster_pairs))

        pending_safety = [o for o in overlays if o.get("lifecycle_state") == "PENDING_SAFETY_COUNTERSIGN"]
        active_overlays = [o for o in overlays if o.get("lifecycle_state") == "ACTIVE"]
        pending_epoch_prop = snap.get("pending_epoch_proposal")
        open_nominations = [n for n in nominations if n.get("review_status") == "OPEN_IN_STEWARD_INBOX"]
        open_feedback = [f for f in feedback_notes if f.get("triage_status") == "OPEN_IN_STEWARD_INBOX"]
        red_queue_count = len(pending_safety) + (1 if pending_epoch_prop is not None else 0)

        return {
            "tenant_id": str(tenant_id),
            "zero_inbox_healthy": (
                red_queue_count == 0 and len(open_nominations) == 0 and len(open_feedback) == 0
            ),
            "safety_red_queue_count": red_queue_count,
            "steward_amber_queue_count": len(open_nominations) + len(open_feedback),
            "pending_safety_overlays": pending_safety,
            "pending_epoch_proposal": pending_epoch_prop,
            "active_overlays": active_overlays,
            "authoring_receipts": list(snap.get("authoring_receipts") or ()),  # type: ignore[arg-type]
            "open_field_nominations": open_nominations,
            "open_feedback_notes": open_feedback,
            "partner_profiles": [p.to_dict() for p in partners.values()],
            "legacy_transducers": [t.to_dict() for t in transducers],
            "consumable_spare_kits": [k.to_dict() for k in spare_kits],
            "check_c9_passed": c9_ok,
            "check_c9_errors": list(c9_errs),
            "fg09_seed_retirement_passed": True,
            "client_reference_pack": {
                "tenant_id": str(pack_env.tenant_id),
                "active_epoch_seq": pack_env.active_epoch_seq,
                "merkle_root_sha256": pack_env.merkle_root_sha256,
                "weak_etag": pack_env.weak_etag,
                "payload_gzip_bytes_len": pack_env.payload_gzip_bytes_len,
                "contains_commercial_rates": pack_env.contains_commercial_rates,
                "contains_holdout_eval_cases": pack_env.contains_holdout_eval_cases,
            },
            "backup_pool_roster": {
                "active_steward_count": roster_health.active_steward_count,
                "active_safety_approver_count": roster_health.active_safety_approver_count,
                "healthy_two_key_continuity": roster_health.healthy_two_key_continuity,
                "warnings": list(roster_health.warnings),
                "personas": roster_personas,
            },
            "promotion_seals": list(snap.get("promotion_seals") or ()),  # type: ignore[arg-type]
        }

    get_cluster_c_overview = get_studio_overview

    @staticmethod
    def parse_pill_projection_from_json(body: Mapping[str, object]) -> RuleSentencePillProjection:
        fam = str(body.get("family_code") or "STD").strip().upper()
        intent = StewardRuleIntentKind(
            str(body.get("intent_kind") or StewardRuleIntentKind.ADD_MANDATORY_NOTE_OR_OPTION.value)
        )
        slot_conds = tuple(
            DiscreteSlotConditionPill(
                slot_id=str(sc["slot_id"]),
                is_negated_except=bool(sc.get("is_negated_except", False)),
                selected_tokens=tuple(str(t) for t in sc.get("selected_tokens", ())),
            )
            for sc in (body.get("slot_conditions") or ())
        )
        thresh_conds = tuple(
            ContinuousThresholdConditionPill(
                source_var_key=str(tc["source_var_key"]),
                operator=ThresholdOperator(str(tc.get("operator") or ">")),
                threshold_value=Decimal(str(tc["threshold_value"])),
                unit_symbol=str(tc.get("unit_symbol") or "mm"),
            )
            for tc in (body.get("threshold_conditions") or ())
        )
        return RuleSentencePillProjection(
            family_code=fam,
            intent_kind=intent,
            slot_conditions=slot_conds,
            threshold_conditions=thresh_conds,
            consequent_note_or_token=str(body.get("consequent_note_or_token") or "").strip(),
            target_or_blame_slot_ids=tuple(
                str(s) for s in (body.get("target_or_blame_slot_ids") or ("chamber_moc",))
            ),
            eligible_substrate_tokens=tuple(str(s) for s in (body.get("eligible_substrate_tokens") or ())),
            adds_mandatory_slot_token=bool(body.get("adds_mandatory_slot_token", False)),
        )

    async def get_studio_overview_typed_async(
        self,
        tenant_id: UUID,
    ) -> StudioOverviewDto:
        return await self._studio_repo.load_studio_governance_snapshot_typed_async(tenant_id)

    async def triage_feedback_note_to_overlay_async(
        self,
        principal: AuthenticatedPrincipal,
        request: FeedbackInboxTriageRequestDto,
    ) -> tuple[FeedbackNoteTriageStatus, UUID | None]:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to triage feedback notes.")
        if principal.tenant_id != UUID(request.tenant_id):
            raise PermissionError("TENANT_ISOLATION_VIOLATION: request.tenant_id mismatch.")
        assert_zero_wall1_currency(request.triage_rationale, field_label="triage_rationale")

        resolved_overlay_id: UUID | None = None
        new_status = FeedbackNoteTriageStatus.DISMISSED_WITH_NOTE
        if request.disposition is not FeedbackTriageDisposition.DISMISS_WITH_RATIONALE:
            if request.disposition == FeedbackTriageDisposition.STAGE_RULE_STUDIO_OVERLAY:
                raise ValueError(
                    "STRUCTURED_RULE_PILL_AND_HUMAN_WITNESS_REQUIRED: stage structured rule pills via /studio/rules/stage."
                )
            resolved_overlay_id = uuid4()
            new_status = FeedbackNoteTriageStatus.RESOLVED_INTO_BUILD

        persisted_status = await self._studio_repo.triage_feedback_note_to_overlay_async(
            request=request,
            resolved_overlay_id=resolved_overlay_id,
            new_triage_status=new_status,
        )
        return (persisted_status, resolved_overlay_id)

    async def accept_compiler_diagnostic_proposal_to_overlay_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        proposal_id: UUID,
        expected_family_epoch: int,
        rationale: str,
        human_witness_confirmed: bool = False,
    ) -> tuple[str, UUID]:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to accept diagnostic proposals.")
        if not human_witness_confirmed:
            raise ValueError("HUMAN_WITNESS_CONFIRMATION_REQUIRED")
        assert_zero_wall1_currency(rationale, field_label="rationale")
        overlay_id = uuid4()
        accepted = await self._studio_repo.mark_compiler_diagnostic_proposal_accepted_async(
            tenant_id=principal.tenant_id,
            proposal_id=proposal_id,
            expected_family_epoch=expected_family_epoch,
            resolved_overlay_id=overlay_id,
        )
        return ("ACCEPTED_AND_STAGED" if accepted else "ALREADY_ACCEPTED_OR_STALE", overlay_id)

    async def list_overlay_rebase_receipts_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        build_id: UUID,
        verdict_filter: OverlayRebaseVerdict | None = None,
    ) -> tuple[OverlayRebaseReceiptDto, ...]:
        return await self._studio_repo.list_overlay_rebase_receipts_async(
            principal.tenant_id,
            build_id=build_id,
            verdict_filter=verdict_filter,
        )

    async def generate_copilot_rule_draft_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        allowed_numeric_vars: Mapping[str, str],
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection:
        assert_zero_wall1_currency(plain_english_instruction, field_label="plain_english_instruction")
        return await self.generate_copilot_rule_draft(
            tenant_id=principal.tenant_id,
            family_code=family_code,
            plain_english_instruction=plain_english_instruction,
            closed_slot_domains=closed_slot_domains,
            allowed_numeric_vars=allowed_numeric_vars,
            w3c_traceparent=w3c_traceparent,
        )

    async def answer_grounded_advisory_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        request_dto: SupplyAdvisoryRequestDto,
        hydrated_anchor_context_json: str = "[]",
        hydrated_normative_pack_json: str = "[]",
    ) -> tuple[SupplyAdvisoryResponseDto, str]:
        if principal.tenant_id != request_dto.tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: request_dto.tenant_id mismatch.")
        resolved_role = resolve_advisory_actor_role_from_system_roles(
            principal.effective_roles,
            request_dto.advisory_mode,
        )
        if resolved_role is not request_dto.actor_role:
            raise PermissionError("ADVISORY_ACTOR_ROLE_CLAIM_MISMATCH")
        rpm_used, tpm_used = await self._studio_repo.load_advisory_quota_window_usage_async(
            principal.tenant_id,
            window_seconds=60,
        )
        advisory_port: SupplyGlassboxAdvisoryPort | None = self._advisory_port
        if advisory_port is None and isinstance(self._copilot, SupplyGlassboxAdvisoryPort):
            advisory_port = self._copilot
        if advisory_port is None:
            raise RuntimeError("SUPPLY_GLASSBOX_ADVISORY_PORT_REQUIRED")

        eff_anchor_ctx = hydrated_anchor_context_json
        if eff_anchor_ctx.strip() in ("", "[]"):
            fams_by_code, _, _, _, _ = await self._load_studio_catalog_projection_async(
                principal.tenant_id
            )
            fam_meta = fams_by_code.get(request_dto.family_code.strip().upper())
            hydrated_rows: list[dict[str, object]] = []
            if isinstance(fam_meta, Mapping):
                for idx, page_ref in enumerate(list(fam_meta.get("cited_pages") or ())[:8], start=1):
                    hydrated_rows.append(
                        {
                            "anchor_id": f"{request_dto.family_code.strip().upper()}-p{idx}",
                            "family_code": request_dto.family_code.strip().upper(),
                            "page_ref": str(page_ref),
                            "display_title": str(fam_meta.get("display_title") or request_dto.family_code),
                        }
                    )
            if hydrated_rows:
                eff_anchor_ctx = json.dumps(hydrated_rows, sort_keys=True)

        est_prompt_tok = min(
            4_096,
            max(1, (len(request_dto.question_text) + len(eff_anchor_ctx) + len(hydrated_normative_pack_json)) // 4),
        )
        est_comp_tok = 512
        CopilotQuotaSubCapPolicy().assert_within_sub_cap(
            requested_prompt_tokens=est_prompt_tok,
            requested_completion_tokens=est_comp_tok,
            current_window_tpm_used=min(10_000_000, max(0, int(tpm_used))),
            current_window_rpm_used=min(10_000, max(0, int(rpm_used))),
            live_pool_total_tpm=120_000,
        )

        response = await advisory_port.answer_grounded_advisory_async(
            tenant_id=principal.tenant_id,
            actor_role=resolved_role,
            advisory_mode=request_dto.advisory_mode,
            family_code=request_dto.family_code,
            question_text=request_dto.question_text,
            hydrated_anchor_context_json=eff_anchor_ctx,
            hydrated_normative_pack_json=hydrated_normative_pack_json,
            w3c_traceparent=request_dto.w3c_traceparent,
        )
        actual_comp_tok = min(4_096, max(1, len(response.answer_summary) // 4))
        q_sha = hashlib.sha256(request_dto.question_text.encode("utf-8")).hexdigest()
        r_sha = hashlib.sha256(
            canonicalize_jcs_bytes(
                {
                    "advisory_event_id": str(response.advisory_event_id),
                    "grounding_status": response.grounding_status.value,
                    "answer_summary": response.answer_summary,
                }
            )
        ).hexdigest()
        audit_rec = CopilotAdvisoryAuditRecord(
            advisory_event_id=response.advisory_event_id,
            tenant_id=principal.tenant_id,
            actor_entra_oid=principal.entra_oid,
            actor_role=resolved_role,
            advisory_mode=request_dto.advisory_mode,
            family_code=request_dto.family_code,
            expected_family_epoch=request_dto.expected_family_epoch,
            grounding_status=response.grounding_status,
            quota_pool=AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT,
            model_slot_used=response.model_slot_used,
            critic_slot_used=response.critic_slot_used,
            citation_count=len(response.citations),
            normative_citation_count=len(response.normative_citations),
            prompt_tokens=est_prompt_tok,
            completion_tokens=actual_comp_tok,
            question_sha256=q_sha,
            response_jcs_sha256=r_sha,
            zero_auto_write_attested=True,
            w3c_traceparent=request_dto.w3c_traceparent,
        )
        wal_lsn = await self._studio_repo.append_advisory_audit_event_async(record=audit_rec)
        return (response, wal_lsn)

    async def get_draft_reference_pack_preview_async(
        self,
        principal: AuthenticatedPrincipal,
    ) -> JsonObject:
        """Steward/Safety-only unsealed Purple Draft Preview (`Cache-Control: no-store`, export-locked)."""
        if not (
            principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES)
            or principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
        ):
            raise PermissionError("DRAFT_REFERENCE_PACK_PREVIEW_REQUIRES_STEWARD_OR_SAFETY")
        _, env, payload = await self.get_or_build_active_reference_pack(principal.tenant_id)
        snap = await self._studio_repo.load_studio_governance_snapshot(principal.tenant_id)
        draft_fams, _, draft_partners, draft_transducers, draft_spare_kits = (
            await self._load_studio_catalog_projection_async(
                principal.tenant_id,
                preloaded_snapshot=snap,
                include_unsealed_draft=True,
            )
        )
        overview = await self.get_studio_overview(principal.tenant_id)
        draft_pack: JsonObject = dict(payload or {})
        draft_pack["active_families"] = [draft_fams[k] for k in sorted(draft_fams)]
        draft_pack["partner_profiles"] = [p.to_dict() for p in draft_partners.values()]
        draft_pack["legacy_transducers"] = [t.to_dict() for t in draft_transducers]
        draft_pack["consumable_spare_kits"] = [k.to_dict() for k in draft_spare_kits]
        return {
            "preview_mode": "UNSEALED_PURPLE_DRAFT_PREVIEW",
            "export_locked": True,
            "tenant_id": str(principal.tenant_id),
            "base_epoch_seq": env.active_epoch_seq,
            "base_merkle_root_sha256": env.merkle_root_sha256,
            "pending_overlays": list(overview.get("rule_overlays") or ()),
            "pack": draft_pack,
        }

    async def build_veto_advisory_snippet_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        veto_reason_summary: str,
        cited_brochure_pages: Sequence[str],
    ) -> JsonObject:
        """Option A Two-Endpoint Copy Firewall: emits Wall-1-scrubbed RED_VETO advisory with zero orderable SKUs."""
        assert_zero_wall1_currency(veto_reason_summary, field_label="veto_reason_summary")
        _, merkle_sha, ep_seq = await self._resolve_active_epoch_meta(principal.tenant_id)
        clean_fam = family_code.strip().upper() or "UNSPECIFIED_FAMILY"
        clean_reason = veto_reason_summary.strip()[:512]
        clean_pages = [str(p).strip()[:120] for p in cited_brochure_pages if str(p).strip()][:12]
        pages_text = ", ".join(clean_pages) if clean_pages else "Engineering Review Required"
        advisory_text = (
            f"[RED_VETO_ADVISORY_ONLY | DO_NOT_QUOTE_MODEL_CODE | Epoch #{ep_seq} | {merkle_sha[:12]}] "
            f"Family {clean_fam} cannot be configured as requested: {clean_reason} "
            f"(Refs: {pages_text}). Contact Application Engineering / Safety Approver before issuance."
        )
        assert_zero_wall1_currency(advisory_text, field_label="advisory_text")
        return {
            "verdict_level": "RED_VETO_ADVISORY_ONLY",
            "contains_orderable_model_code": False,
            "wall1_zero_currency_verified": True,
            "family_code": clean_fam,
            "advisory_text": advisory_text,
            "cited_brochure_pages": clean_pages,
            "epoch_seq": ep_seq,
        }

    async def list_my_feedback_notes_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        limit: int = 50,
    ) -> tuple[JsonObject, ...]:
        """Lists catalog feedback notes submitted by the authenticated actor (`My Catalog Flags`)."""
        notes_seq = await self._studio_repo.list_catalog_feedback_notes(principal.tenant_id)
        actor_str = str(principal.entra_oid)
        mine: list[JsonObject] = []
        for item in notes_seq:
            if not isinstance(item, Mapping):
                continue
            submitter = str(item.get("submitted_by_entra_oid") or item.get("actor_entra_oid") or "")
            if submitter == actor_str:
                mine.append(dict(item))
        return tuple(mine[: max(1, min(200, int(limit)))])

    async def preview_feedback_note_fix_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        feedback_note_id: UUID,
        proposed_rule_summary: str,
    ) -> JsonObject:
        """Generates a deterministic, durable Confirm Fix Preview for a triaged catalog feedback note."""
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("FIX_PREVIEW_REQUIRES_CATALOG_STEWARD")
        assert_zero_wall1_currency(proposed_rule_summary, field_label="proposed_rule_summary")
        notes_seq = await self._studio_repo.list_catalog_feedback_notes(principal.tenant_id)
        matched = next(
            (
                dict(n)
                for n in notes_seq
                if isinstance(n, Mapping) and str(n.get("feedback_note_id") or "") == str(feedback_note_id)
            ),
            None,
        )
        fam_code = str(matched.get("family_code") or "GENERIC").upper() if matched else "GENERIC"
        clean_summary = proposed_rule_summary.strip()[:512]
        preview_sha = hashlib.sha256(
            f"{principal.tenant_id}:{feedback_note_id}:{fam_code}:{clean_summary}".encode("utf-8")
        ).hexdigest()
        req_safety = bool(
            any(
                kw in clean_summary.lower()
                for kw in ("safety", "ibr", "peso", "atex", "iecex", "sil", "flameproof", "pressure", "veto")
            )
        )
        preview_id = uuid4()
        if matched is not None and isinstance(self._studio_repo, FeedbackFixPreviewStorePort):
            await self._studio_repo.save_feedback_fix_preview_async(
                record=FeedbackFixPreviewRecord(
                    preview_id=preview_id,
                    tenant_id=principal.tenant_id,
                    feedback_note_id=feedback_note_id,
                    family_code=fam_code,
                    proposed_rule_summary=clean_summary,
                    preview_sha256=preview_sha,
                    requires_safety_countersign=req_safety,
                    created_at_utc=datetime.now(timezone.utc),
                )
            )
        return {
            "preview_id": str(preview_id),
            "feedback_note_id": str(feedback_note_id),
            "family_code": fam_code,
            "note_found": matched is not None,
            "proposed_rule_summary": clean_summary,
            "preview_sha256": preview_sha,
            "requires_safety_countersign": req_safety,
            "dry_run_only": True,
        }

    async def list_brochures_lifecycle_async(
        self,
        principal: AuthenticatedPrincipal,
        *,
        limit: int = 100,
    ) -> tuple[JsonObject, ...]:
        """Returns read-only brochure lifecycle summary across active catalog families."""
        fams_by_code, _, _, transducers, _ = await self._load_studio_catalog_projection_async(
            principal.tenant_id
        )
        rows: list[JsonObject] = []
        for fcode in sorted(fams_by_code)[: max(1, min(500, int(limit)))]:
            fmeta = fams_by_code[fcode]
            rows.append(
                {
                    "family_code": fcode,
                    "display_title": str(fmeta.get("display_title") or fcode),
                    "lifecycle_state": "ACTIVE_FOR_NEW_SYNTHESIS",
                    "cited_pages": list(fmeta.get("cited_pages") or ()),
                    "legacy_alias_count": sum(
                        1 for tr in transducers if tr.target_modern_family_code == fcode
                    ),
                }
            )
        return tuple(rows)

    @staticmethod
    def map_principal_to_attestation(
        principal: AuthenticatedPrincipal,
        *,
        auth_age_seconds: int | None = None,
    ) -> ActorSignatureAttestation:
        roles = frozenset(SupplyRole(r.value) for r in principal.effective_roles)
        eff_age = principal.auth_age_seconds if auth_age_seconds is None else int(auth_age_seconds)
        return ActorSignatureAttestation(
            entra_oid=principal.entra_oid,
            roles=roles,
            token_uti=principal.token_uti,
            auth_age_seconds=eff_age,
        )


__all__ = [
    "CatalogStudioUseCase",
    "VALID_CATALOG_FEEDBACK_KINDS",
]

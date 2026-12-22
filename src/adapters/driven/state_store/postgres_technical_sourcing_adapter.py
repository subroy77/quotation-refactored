"""Single-Mode PostgreSQL 16 Rupee-Free Technical Sourcing & Lead-Time Adapter (`031`, `033`, `034`, `009`, `015`, `016`).

Coordinates (`RULE-03`):
- [Row 1: System of Record x Col 1: PostgreSQL 16 `FORCE RLS` Read-Only Hydration + Pure Sourcing Kernel]
- Is It a Sidecar?: NO (enforces the conjunctive `P-15` sub-vendor admission gate inside
  `tenant_scoped_read_tx`, closes the transaction before deterministic lead-time lattice,
  statutory witness adder, OEM cert expiry, mandatory barrier, and bounded `Loop A` evaluation).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import tenant_scoped_read_tx
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.contexts.sourcing_costing.aggregates import VendorSourcingAggregate
from src.core.ports.driven.sourcing_and_valuation_ports import VendorSourcingPort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.lyapunov_and_attention_contracts import MAX_MACRO_REENTRY_CYCLES
from src.core.shared_kernel.primitives import ScopeStatus
from src.core.shared_kernel.sourcing_and_valuation_models import (
    GroupSourcingResolution,
    LeadTimeTier,
    ScheduleCollisionBacktrackDirective,
    SourcingChannelKind,
    SubvendorTechnicalOfferProjection,
)

_VERIFIED_POST_OCR_STATES: frozenset[str] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED.value,
        PostOcrVerificationState.VERIFIED_ADMITTED.value,
    }
)
_LEAD_TIME_TIER_RANK: dict[LeadTimeTier, int] = {
    LeadTimeTier.STD_2_4_WKS: 0,
    LeadTimeTier.EXT_4_6_WKS: 1,
    LeadTimeTier.EXOTIC_8_12_WKS: 2,
}
_LEAD_TIME_TIER_BOUNDS: dict[LeadTimeTier, tuple[int, int]] = {
    LeadTimeTier.STD_2_4_WKS: (2, 4),
    LeadTimeTier.EXT_4_6_WKS: (4, 6),
    LeadTimeTier.EXOTIC_8_12_WKS: (8, 12),
}
_INT_WEEKS_RE = re.compile(r"\b(\d{1,3})\b", re.ASCII)
_CLAUSE_KEY_TOKEN_SPLIT_RE = re.compile(r"[^A-Z0-9]+", re.ASCII)
_WITNESS_CLAUSE_KEYS: frozenset[str] = frozenset(
    {
        "STATUTORY_WITNESS",
        "THIRD_PARTY_INSPECTION",
        "TPI_WITNESS",
        "IBR_WITNESS",
        "HYDRO_WITNESS",
        "WITNESS_INSPECTION",
    }
)
_DELIVERY_CAP_KEYS: frozenset[str] = frozenset(
    {
        "MAX_DELIVERY_WEEKS",
        "DELIVERY_SCHEDULE_MAX_WEEKS",
        "BUYER_MAX_DELIVERY_WEEKS",
        "REQUIRED_DELIVERY_WEEKS",
    }
)
_DEFAULT_FOREIGN_RMA_RTB_NOTICE: str = (
    "Return-to-Base (RTB) factory service required with OEM; field repair is not applicable."
)
_CERT_EXPIRY_WARNING_DAYS: int = 60


def _join_lead_time_tier(lhs: LeadTimeTier, rhs: LeadTimeTier) -> LeadTimeTier:
    return lhs if _LEAD_TIME_TIER_RANK[lhs] >= _LEAD_TIME_TIER_RANK[rhs] else rhs


def _tier_from_weeks(min_weeks: int, max_weeks: int) -> LeadTimeTier:
    if min_weeks >= 8 or max_weeks > 6:
        return LeadTimeTier.EXOTIC_8_12_WKS
    if min_weeks >= 4 or max_weeks > 4:
        return LeadTimeTier.EXT_4_6_WKS
    return LeadTimeTier.STD_2_4_WKS


def _parse_positive_weeks(raw_text: str) -> int | None:
    match = _INT_WEEKS_RE.search(raw_text or "")
    if not match:
        return None
    val = int(match.group(1))
    return val if val > 0 else None


def _coerce_optional_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw)[:10])


def _is_witness_clause_key(key_up: str) -> bool:
    """True for a witness/inspection clause key; `IBR` must be a whole token.

    A substring test matched `IBR` inside `CALIBRATION`, adding witness lead time to quotes
    that only asked for a calibration certificate.
    """
    if key_up in _WITNESS_CLAUSE_KEYS or "WITNESS" in key_up:
        return True
    tokens = set(_CLAUSE_KEY_TOKEN_SPLIT_RE.split(key_up))
    return "IBR" in tokens and "NON" not in tokens


def _statutory_cert_warning(certs: Any, today_utc: Any) -> str | None:
    """Warning for a family's statutory certificates, or `None` when one is safely valid.

    `certs` holds `(cert_no, jurisdiction, valid_until, status)` rows. A superseded or expired
    certificate is not a problem while another ACTIVE one has more than the warning window left.
    """
    rows = list(certs)
    if not rows:
        return None
    expiring: list[tuple[Any, str]] = []
    expired: list[tuple[Any, str]] = []
    inactive: list[str] = []
    for cert_no, jur_code, valid_until, status_str in rows:
        if status_str != "ACTIVE":
            inactive.append(f"Statutory certificate {cert_no} ({jur_code}) status is {status_str}.")
            continue
        if valid_until is None:
            return None
        days_left = (valid_until - today_utc).days
        if days_left > _CERT_EXPIRY_WARNING_DAYS:
            return None
        if days_left <= 0:
            expired.append(
                (valid_until, f"Statutory certificate {cert_no} ({jur_code}) expired on {valid_until.isoformat()}.")
            )
        else:
            expiring.append(
                (
                    valid_until,
                    f"Statutory certificate {cert_no} ({jur_code}) expires within "
                    f"{days_left} days ({valid_until.isoformat()}).",
                )
            )
    # Report the best certificate the family still has: latest-expiring, then latest-expired.
    for bucket in (expiring, expired):
        if bucket:
            return max(bucket, key=lambda item: item[0])[1]
    return inactive[0]


class PostgresTechnicalSourcingAdapter(VendorSourcingPort):
    """Single-mode PG16 rupee-free `v_sourcing` adapter enforcing P-15 admission & bounded Loop A."""

    def __init__(self, pool: Any) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool

    async def resolve_technical_sourcing_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_bom_basis: int,
        subvendor_offers: tuple[SubvendorTechnicalOfferProjection, ...],
        loop_a_fuel_remaining: int,
    ) -> tuple[VendorSourcingAggregate, tuple[GroupSourcingResolution, ...]]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_SOURCING")
        if isinstance(v_bom_basis, bool) or not isinstance(v_bom_basis, int) or v_bom_basis < 0:
            raise ValueError("v_bom_basis must be strict non-negative int")
        if (
            isinstance(loop_a_fuel_remaining, bool)
            or not isinstance(loop_a_fuel_remaining, int)
            or not (0 <= loop_a_fuel_remaining <= MAX_MACRO_REENTRY_CYCLES)
        ):
            raise ValueError(f"loop_a_fuel_remaining must be strict int in 0..{MAX_MACRO_REENTRY_CYCLES}")

        cluster_rows: list[tuple[Any, ...]] = []
        clause_rows: list[tuple[Any, ...]] = []
        slot_tier_by_family: dict[str, LeadTimeTier] = {}
        oem_origin_by_model: dict[str, tuple[str | None, str]] = {}
        barriers_by_model: dict[str, set[str]] = {}
        barriers_by_family: dict[str, set[str]] = {}
        certs_by_family: dict[str, list[tuple[str, str, date | None, str]]] = {}

        # Phase A: Conjunctive P-15 provenance gate + read-only context hydration (`tenant_scoped_read_tx`).
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if subvendor_offers:
                    offer_ids = [str(o.artifact_id) for o in subvendor_offers]
                    await cur.execute(
                        """
                        SELECT artifact_id, airlock_disposition, post_ocr_verification_state
                          FROM public.demand_case_artifacts
                         WHERE tenant_id = %s
                           AND quote_case_uuid = %s
                           AND artifact_id = ANY(%s::uuid[])
                        """,
                        (str(tenant_id), str(quote_case_uuid), offer_ids),
                    )
                    prov_rows = await cur.fetchall()
                    prov_by_id: dict[UUID, tuple[str | None, str]] = {
                        UUID(str(r[0])): (str(r[1]) if r[1] is not None else None, str(r[2]))
                        for r in prov_rows
                    }
                    for offer in subvendor_offers:
                        prov = prov_by_id.get(offer.artifact_id)
                        if prov is None:
                            raise Wall1QuarantineBypassError(
                                f"Unverified sub-vendor artifact provenance rejected fail-closed: {offer.artifact_id}"
                            )
                        disposition, post_ocr_state = prov
                        if (
                            disposition != AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER.value
                            or post_ocr_state not in _VERIFIED_POST_OCR_STATES
                        ):
                            raise Wall1QuarantineBypassError(
                                "Only verified ADMIT_SUBVENDOR_TECHNICAL_OFFER may enter technical sourcing."
                            )

                await cur.execute(
                    """
                    SELECT spec_group_id, selected_family_code, synthesized_model_code,
                           sourcing_channel, governing_lead_time_tier,
                           governing_min_weeks, governing_max_weeks,
                           statutory_witness_adder_weeks, oem_origin_iso2,
                           oem_cert_expiry_warning, rma_rtb_notice,
                           mandatory_barrier_codes
                      FROM public.demand_configured_clusters
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY spec_group_id ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                cluster_rows = list(await cur.fetchall())

                await cur.execute(
                    """
                    SELECT attribute_key, canonical_value_text
                      FROM public.demand_deontic_clauses
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                clause_rows = list(await cur.fetchall())

                families = sorted({str(r[1]) for r in cluster_rows if r[1]})
                if families:
                    await cur.execute(
                        """
                        SELECT family_code, lead_time_tier
                          FROM public.supply_slot_option_preferences_and_hooks
                         WHERE tenant_id = %s
                           AND family_code = ANY(%s::text[])
                        """,
                        (str(tenant_id), families),
                    )
                    for fam_code, tier_str in await cur.fetchall():
                        tier = LeadTimeTier(str(tier_str))
                        prev = slot_tier_by_family.get(str(fam_code))
                        slot_tier_by_family[str(fam_code)] = (
                            _join_lead_time_tier(prev, tier) if prev is not None else tier
                        )

                    await cur.execute(
                        """
                        SELECT oem_model_code, country_of_origin_iso2, origin_classification
                          FROM public.supply_compiled_oem_matrices
                         WHERE tenant_id = %s
                           AND is_active_row = TRUE
                           AND family_code = ANY(%s::text[])
                        """,
                        (str(tenant_id), families),
                    )
                    for model_code, iso2, origin_cls in await cur.fetchall():
                        clean_iso = str(iso2).strip().upper() if iso2 is not None else None
                        oem_origin_by_model[str(model_code).strip().upper()] = (clean_iso, str(origin_cls))

                    await cur.execute(
                        """
                        SELECT family_code, oem_model_code, companion_device_code
                          FROM public.supply_compiled_oem_barrier_couplings
                         WHERE tenant_id = %s
                           AND is_active_row = TRUE
                           AND coupling_disposition = 'MUST_ATTACH'
                           AND family_code = ANY(%s::text[])
                        """,
                        (str(tenant_id), families),
                    )
                    for fam_code, model_code, device_code in await cur.fetchall():
                        barriers_by_family.setdefault(str(fam_code), set()).add(str(device_code))
                        barriers_by_model.setdefault(str(model_code).strip().upper(), set()).add(
                            str(device_code)
                        )

                    await cur.execute(
                        """
                        SELECT cert_number, jurisdiction_code, valid_until_date,
                               lifecycle_status, covered_families
                          FROM public.supply_statutory_cert_artifacts
                         WHERE tenant_id = %s
                           AND covered_families && %s::text[]
                        """,
                        (str(tenant_id), families),
                    )
                    for cert_no, jur_code, valid_until, status_str, cov_fams in await cur.fetchall():
                        v_date = _coerce_optional_date(valid_until)
                        for fam in cov_fams or ():
                            certs_by_family.setdefault(str(fam), []).append(
                                (str(cert_no), str(jur_code), v_date, str(status_str))
                            )

        # Phase B: Read tx is CLOSED; execute pure deterministic rupee-free compute (`0` floats).
        buyer_max_delivery_weeks: int | None = None
        global_witness_adder_weeks = 0
        for attr_key, canonical_val in clause_rows:
            key_up = str(attr_key or "").strip().upper()
            val_str = str(canonical_val or "").strip()
            if key_up in _DELIVERY_CAP_KEYS:
                parsed_cap = _parse_positive_weeks(val_str)
                if parsed_cap is not None:
                    buyer_max_delivery_weeks = (
                        min(buyer_max_delivery_weeks, parsed_cap)
                        if buyer_max_delivery_weeks is not None
                        else parsed_cap
                    )
            elif _is_witness_clause_key(key_up):
                if val_str.upper() not in ("", "FALSE", "NO", "NONE", "0"):
                    global_witness_adder_weeks = max(global_witness_adder_weeks, 2)

        today_utc = datetime.now(timezone.utc).date()
        resolutions: list[GroupSourcingResolution] = []
        matched_offer_ids: set[UUID] = set()
        remaining_fuel = loop_a_fuel_remaining

        for crow in cluster_rows:
            spec_group_id = str(crow[0])
            family_code = str(crow[1])
            model_code = str(crow[2]) if crow[2] is not None else ""
            model_up = model_code.strip().upper()
            channel = SourcingChannelKind(str(crow[3]))
            tier = LeadTimeTier(str(crow[4]))
            base_min_wks = max(0, int(crow[5]))
            base_max_wks = max(base_min_wks, int(crow[6]))
            witness_adder = max(int(crow[7]), global_witness_adder_weeks)
            origin_iso2 = str(crow[8]).strip().upper() if crow[8] is not None else None
            cert_warning = str(crow[9]) if crow[9] is not None else None
            rma_notice = str(crow[10]) if crow[10] is not None else None
            barriers: set[str] = {str(b) for b in (crow[11] or ())}

            # Max-lattice join with 016 slot preference tier.
            pref_tier = slot_tier_by_family.get(family_code)
            if pref_tier is not None:
                tier = _join_lead_time_tier(tier, pref_tier)

            # Match verified subvendor offers to this cluster.
            group_offer_ids: list[UUID] = []
            for offer in subvendor_offers:
                offer_models = {m.strip().upper() for m in offer.quoted_model_codes}
                if (
                    (model_up and model_up in offer_models)
                    or offer.subvendor_reference_code == spec_group_id
                ):
                    group_offer_ids.append(offer.artifact_id)
                    matched_offer_ids.add(offer.artifact_id)
                    if offer.stated_delivery_weeks_min is not None:
                        base_min_wks = max(base_min_wks, offer.stated_delivery_weeks_min)
                    if offer.stated_delivery_weeks_max is not None:
                        base_max_wks = max(base_max_wks, offer.stated_delivery_weeks_max, base_min_wks)
                    tier = _join_lead_time_tier(tier, _tier_from_weeks(base_min_wks, base_max_wks))
                    if channel == SourcingChannelKind.IN_HOUSE_MANUFACTURED:
                        channel = SourcingChannelKind.BOUGHT_OUT_OEM_PARTNER

            # Hydrate OEM origin & mandatory MUST_ATTACH safety barriers from 009.
            oem_meta = oem_origin_by_model.get(model_up)
            if oem_meta is not None:
                if origin_iso2 is None and oem_meta[0] is not None:
                    origin_iso2 = oem_meta[0]
            barriers.update(barriers_by_family.get(family_code, ()))
            barriers.update(barriers_by_model.get(model_up, ()))

            # Check 015 statutory certificate expiry window (`<= 60` days or expired/suspended).
            if cert_warning is None:
                cert_warning = _statutory_cert_warning(
                    certs_by_family.get(family_code, ()), today_utc
                )

            # Apply tier floor + statutory witness adder weeks.
            tier_min, tier_max = _LEAD_TIME_TIER_BOUNDS[tier]
            gov_min = max(base_min_wks, tier_min) + witness_adder
            gov_max = max(base_max_wks + witness_adder, tier_max + witness_adder, gov_min)

            if channel is SourcingChannelKind.FOREIGN_OEM_RMA_SERVICE and (
                rma_notice is None or not rma_notice.strip()
            ):
                rma_notice = _DEFAULT_FOREIGN_RMA_RTB_NOTICE

            # Bounded Loop A schedule-collision directive (`0 <= next_fuel < MAX_MACRO_REENTRY_CYCLES`).
            loop_a_directive: ScheduleCollisionBacktrackDirective | None = None
            if (
                buyer_max_delivery_weeks is not None
                and gov_min > buyer_max_delivery_weeks
                and remaining_fuel > 0
            ):
                remaining_fuel -= 1
                loop_a_directive = ScheduleCollisionBacktrackDirective(
                    spec_group_id=spec_group_id,
                    buyer_max_delivery_weeks=buyer_max_delivery_weeks,
                    computed_min_weeks=gov_min,
                    offending_slot_id="governing_lead_time_tier",
                    offending_token=tier.value,
                    remaining_fuel=remaining_fuel,
                )

            resolutions.append(
                GroupSourcingResolution(
                    spec_group_id=spec_group_id,
                    sourcing_channel=channel,
                    governing_lead_time_tier=tier,
                    governing_min_weeks=gov_min,
                    governing_max_weeks=gov_max,
                    statutory_witness_adder_weeks=witness_adder,
                    oem_origin_iso2=origin_iso2,
                    oem_cert_expiry_warning=cert_warning,
                    mandatory_barrier_codes=tuple(sorted(barriers)),
                    matched_subvendor_artifact_ids=tuple(group_offer_ids),
                    rma_rtb_notice=rma_notice,
                    loop_a_directive=loop_a_directive,
                )
            )

        # Resolve any verified sub-vendor offers that did not match a pre-configured 034 cluster.
        for offer in subvendor_offers:
            if offer.artifact_id in matched_offer_ids:
                continue
            min_wks = offer.stated_delivery_weeks_min if offer.stated_delivery_weeks_min is not None else 4
            max_wks = (
                offer.stated_delivery_weeks_max
                if offer.stated_delivery_weeks_max is not None
                else max(6, min_wks)
            )
            gov_min = min_wks + global_witness_adder_weeks
            gov_max = max(max_wks + global_witness_adder_weeks, gov_min)
            tier = _join_lead_time_tier(LeadTimeTier.EXT_4_6_WKS, _tier_from_weeks(min_wks, max_wks))
            loop_a_directive = None
            if (
                buyer_max_delivery_weeks is not None
                and gov_min > buyer_max_delivery_weeks
                and remaining_fuel > 0
            ):
                remaining_fuel -= 1
                loop_a_directive = ScheduleCollisionBacktrackDirective(
                    spec_group_id=offer.subvendor_reference_code,
                    buyer_max_delivery_weeks=buyer_max_delivery_weeks,
                    computed_min_weeks=gov_min,
                    offending_slot_id="subvendor_delivery_weeks",
                    offending_token=tier.value,
                    remaining_fuel=remaining_fuel,
                )
            resolutions.append(
                GroupSourcingResolution(
                    spec_group_id=offer.subvendor_reference_code,
                    sourcing_channel=SourcingChannelKind.BOUGHT_OUT_OEM_PARTNER,
                    governing_lead_time_tier=tier,
                    governing_min_weeks=gov_min,
                    governing_max_weeks=gov_max,
                    statutory_witness_adder_weeks=global_witness_adder_weeks,
                    oem_origin_iso2=None,
                    oem_cert_expiry_warning=None,
                    mandatory_barrier_codes=(),
                    matched_subvendor_artifact_ids=(offer.artifact_id,),
                    rma_rtb_notice=None,
                    loop_a_directive=loop_a_directive,
                )
            )

        if resolutions:
            agg_min = max(r.governing_min_weeks for r in resolutions)
            agg_max = max(r.governing_max_weeks for r in resolutions)
            delivery_note = f"{agg_min}-{agg_max} weeks technical lead time"
        else:
            delivery_note = "2-4 weeks standard technical lead time"

        sourcing_agg = VendorSourcingAggregate(
            canonical_case_id=str(quote_case_uuid),
            v_sourcing=1,
            v_bom_basis=v_bom_basis,
            scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            standard_delivery_weeks_note=delivery_note,
        )
        return sourcing_agg, tuple(resolutions)


__all__ = ["PostgresTechnicalSourcingAdapter"]

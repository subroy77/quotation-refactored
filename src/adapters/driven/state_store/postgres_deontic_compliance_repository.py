"""Single-Mode PostgreSQL 16 Deontic Compliance & Precedence Repository Adapter (`033`, `054`, `060`).

Implements:
- `DeonticCompliancePolicyRepositoryPort` (`supply_tenant_band_b_policies` domain `DEMAND_MISSING_FACT_AND_TOXIC_GUARDS`)
- `DeonticCompliancePersistencePort` (`demand_compliance_verdicts`, `demand_technical_assumptions`, `demand_toxic_input_anomalies`)
- `CompliancePrecedenceRepositoryPort` (`demand_case_parties`, `demand_authority_supersession_receipts`,
  `demand_conflict_resolutions`, `demand_commercial_handoff_items`)

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: PostgreSQL 16 FORCE RLS]
- Is It a Sidecar?: NO (`0` new migrations, `0` floats, reads strictly inside `tenant_scoped_read_tx`,
  writes strictly inside `tenant_scoped_tx`, WORM-respecting append-only supersession receipts).
"""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.requirements_compliance.deontic_compliance_guards import (
    DeonticComplianceEvaluationResult,
    ExplicitTechnicalAssumptionRecord,
    IntrinsicSafetyBarrierDisposition,
    MissingFactPolicyProfile,
    MissingFactSlotRule,
    MissingFactTier,
    SwitchPolarityRule,
    ToxicAnomalyCode,
    ToxicInputAnomalyCard,
    ToxicInputGuardPolicyProfile,
)
from src.core.ports.driven.compliance_precedence_ports import (
    CompliancePrecedenceRepositoryPort,
)
from src.core.ports.driven.deontic_compliance_ports import (
    DeonticCompliancePersistencePort,
    DeonticCompliancePolicyRepositoryPort,
)
from src.core.shared_kernel.compliance_precedence_contracts import (
    AuthoritySupersessionReceipt,
    CasePartyGraph,
    CasePartyNode,
    CasePartyRole,
    CommercialHandoffClausePointer,
    ConflictResolutionDecision,
    GtcClauseChannel,
    PrecedenceConflictAssistCard,
)
from src.core.shared_kernel.primitives import TrafficLightAttention
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.systems.specification_compliance_engine import (
    ComplianceRegime,
    DeonticComplianceVerdict,
    DeonticModality,
    VerdictState,
)

_POLICY_DOMAIN_DEONTIC: str = "DEMAND_MISSING_FACT_AND_TOXIC_GUARDS"


def _parse_json_obj(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return dict(val)
    if isinstance(val, str) and val.strip():
        parsed = json.loads(val)
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _default_missing_fact_policy(pinned_epoch_sha256: str) -> MissingFactPolicyProfile:
    version_sha = hashlib.sha256(f"default-missing-fact:{pinned_epoch_sha256}".encode("utf-8")).hexdigest()
    return MissingFactPolicyProfile(
        policy_version_sha256=version_sha,
        rules=(),
        default_unlisted_attribute_tier=MissingFactTier.TIER_C_SAFETY_OR_SIZING_DEFERRAL,
    )


def _default_toxic_guard_policy(pinned_epoch_sha256: str) -> ToxicInputGuardPolicyProfile:
    version_sha = hashlib.sha256(f"default-toxic-guard:{pinned_epoch_sha256}".encode("utf-8")).hexdigest()
    return ToxicInputGuardPolicyProfile(
        policy_version_sha256=version_sha,
        min_pressure_bar_g=Decimal("-1.01325"),
        max_pressure_bar_g=Decimal("1000"),
        min_temperature_c=Decimal("-273.15"),
        max_temperature_c=Decimal("1200"),
        max_intra_doc_range_ratio_bps=50_000,
        solid_phase_service_tokens=("POWDER", "GRANULES", "FLY_ASH", "CEMENT", "BULK_SOLIDS"),
        liquid_only_family_codes=(),
        switch_polarity_rules=(
            SwitchPolarityRule(alarm_keyword="LOW_LEVEL_TRIP", expected_action="FALLING"),
            SwitchPolarityRule(alarm_keyword="HIGH_LEVEL_TRIP", expected_action="RISING"),
        ),
    )


def _try_parse_uuid(raw: str | None) -> UUID | None:
    if not raw:
        return None
    try:
        return UUID(str(raw).strip())
    except ValueError:
        return None


class PostgresDeonticComplianceRepositoryAdapter(
    DeonticCompliancePolicyRepositoryPort,
    DeonticCompliancePersistencePort,
    CompliancePrecedenceRepositoryPort,
):
    """Single-mode PG16 repository backing `DeonticComplianceMediator` (`033`, `054`, `060`)."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresDeonticComplianceRepositoryAdapter")

    # ------------------------------------------------------------------
    # DeonticCompliancePolicyRepositoryPort
    # ------------------------------------------------------------------

    async def _load_band_b_deontic_payload(self, tenant_id: UUID) -> tuple[dict[str, Any], str] | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT policy_payload_json, policy_sha256
                      FROM public.supply_tenant_band_b_policies
                     WHERE tenant_id = %s
                       AND policy_domain = %s
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id), _POLICY_DOMAIN_DEONTIC),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _parse_json_obj(row[0]), str(row[1]).strip().lower()

    async def load_missing_fact_policy(
        self,
        *,
        tenant_id: UUID,
        pinned_epoch_sha256: str,
    ) -> MissingFactPolicyProfile:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMPLIANCE_POLICY")
        loaded = await self._load_band_b_deontic_payload(tenant_id)
        if loaded is None:
            return _default_missing_fact_policy(pinned_epoch_sha256)
        payload, pol_sha = loaded
        raw_mf = payload.get("missing_fact_policy")
        if not isinstance(raw_mf, dict):
            return _default_missing_fact_policy(pinned_epoch_sha256)
        rules: list[MissingFactSlotRule] = []
        for r in raw_mf.get("rules") or ():
            if not isinstance(r, dict):
                continue
            fam = str(r.get("family_code") or "").strip()
            attr = str(r.get("attribute_key") or "").strip()
            tier_raw = str(r.get("tier") or MissingFactTier.TIER_C_SAFETY_OR_SIZING_DEFERRAL.value)
            if fam and attr:
                rules.append(
                    MissingFactSlotRule(
                        family_code=fam,
                        attribute_key=attr,
                        tier=MissingFactTier(tier_raw),
                        derivation_rule_id=str(r["derivation_rule_id"]) if r.get("derivation_rule_id") else None,
                        pre_po_confirmation_template=(
                            str(r["pre_po_confirmation_template"])
                            if r.get("pre_po_confirmation_template")
                            else None
                        ),
                    )
                )
        default_tier_raw = str(
            raw_mf.get("default_unlisted_attribute_tier")
            or MissingFactTier.TIER_C_SAFETY_OR_SIZING_DEFERRAL.value
        )
        return MissingFactPolicyProfile(
            policy_version_sha256=pol_sha,
            rules=tuple(rules),
            default_unlisted_attribute_tier=MissingFactTier(default_tier_raw),
        )

    async def load_toxic_input_guard_policy(
        self,
        *,
        tenant_id: UUID,
        pinned_epoch_sha256: str,
    ) -> ToxicInputGuardPolicyProfile:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMPLIANCE_POLICY")
        loaded = await self._load_band_b_deontic_payload(tenant_id)
        if loaded is None:
            return _default_toxic_guard_policy(pinned_epoch_sha256)
        payload, pol_sha = loaded
        raw_tg = payload.get("toxic_input_guard_policy")
        if not isinstance(raw_tg, dict):
            return _default_toxic_guard_policy(pinned_epoch_sha256)
        pol_rules = tuple(
            SwitchPolarityRule(
                alarm_keyword=str(sr["alarm_keyword"]),
                expected_action=str(sr["expected_action"]),
            )
            for sr in (raw_tg.get("switch_polarity_rules") or ())
            if isinstance(sr, dict) and sr.get("alarm_keyword") and sr.get("expected_action")
        )
        return ToxicInputGuardPolicyProfile(
            policy_version_sha256=pol_sha,
            min_pressure_bar_g=Decimal(str(raw_tg.get("min_pressure_bar_g", "-1.01325"))),
            max_pressure_bar_g=Decimal(str(raw_tg.get("max_pressure_bar_g", "1000"))),
            min_temperature_c=Decimal(str(raw_tg.get("min_temperature_c", "-273.15"))),
            max_temperature_c=Decimal(str(raw_tg.get("max_temperature_c", "1200"))),
            max_intra_doc_range_ratio_bps=int(raw_tg.get("max_intra_doc_range_ratio_bps", 50_000)),
            solid_phase_service_tokens=tuple(
                str(t) for t in (raw_tg.get("solid_phase_service_tokens") or ())
            ),
            liquid_only_family_codes=tuple(
                str(c) for c in (raw_tg.get("liquid_only_family_codes") or ())
            ),
            switch_polarity_rules=pol_rules,
        )

    # ------------------------------------------------------------------
    # DeonticCompliancePersistencePort
    # ------------------------------------------------------------------

    async def persist_compliance_evaluation(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_compliance: int,
        result: DeonticComplianceEvaluationResult,
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMPLIANCE_PERSISTENCE")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for verdict in result.verdicts:
                    v_uuid = _try_parse_uuid(verdict.verdict_id) or uuid4()
                    diag_json = canonicalize_jcs_bytes(
                        {
                            "verdict_id": verdict.verdict_id,
                            "deontic_modality": verdict.deontic_modality.value,
                            "authority_stratum": verdict.authority_stratum,
                            "summary_text": verdict.summary_text,
                            "source_span_ids": list(verdict.source_span_ids),
                            "counterexample_detail": verdict.counterexample_detail,
                            "v_intake_basis": int(result.v_intake_basis),
                            "requires_engineer_assist": bool(result.requires_engineer_assist),
                            "requires_buyer_rfi": bool(result.requires_buyer_rfi),
                        }
                    ).decode("utf-8")
                    await cur.execute(
                        """
                        INSERT INTO public.demand_compliance_verdicts (
                            tenant_id, verdict_id, quote_case_uuid, revision_label,
                            v_compliance, line_uuid, clause_id, attribute_key,
                            verdict_state, epistemic_regime, wald_short_circuit_triggered,
                            diagnostic_payload_json
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, NULL, NULL, %s,
                            %s, %s, %s,
                            %s::jsonb
                        )
                        ON CONFLICT (tenant_id, verdict_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(v_uuid),
                            str(quote_case_uuid),
                            revision_label,
                            int(v_compliance),
                            verdict.clause_domain or "general",
                            verdict.verdict_state.value,
                            verdict.compliance_regime.value,
                            bool(result.wald_short_circuit_triggered),
                            diag_json,
                        ),
                    )

                for anomaly in result.anomalies:
                    a_uuid = _try_parse_uuid(anomaly.anomaly_id) or uuid4()
                    line_id = _try_parse_uuid(anomaly.line_uuid)
                    await cur.execute(
                        """
                        INSERT INTO public.demand_toxic_input_anomalies (
                            tenant_id, anomaly_id, quote_case_uuid, revision_label,
                            v_compliance, line_uuid, anomaly_code, attention,
                            observed_raw_value, violated_bound_or_peer_ref,
                            source_span_ids, blocks_solver
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s,
                            %s, %s
                        )
                        ON CONFLICT (tenant_id, anomaly_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(a_uuid),
                            str(quote_case_uuid),
                            revision_label,
                            int(v_compliance),
                            str(line_id) if line_id is not None else None,
                            anomaly.code.value,
                            anomaly.attention.value,
                            anomaly.observed_raw_value,
                            anomaly.violated_bound_or_peer_ref,
                            list(anomaly.source_span_ids),
                            bool(anomaly.blocks_solver),
                        ),
                    )

                for assumption in result.assumptions:
                    line_id = _try_parse_uuid(assumption.line_uuid)
                    if line_id is None:
                        continue
                    asm_uuid = _try_parse_uuid(assumption.assumption_id) or uuid4()
                    asm_sha = assumption.assumption_jcs_sha256 or hashlib.sha256(
                        canonicalize_jcs_bytes(
                            {
                                "line_uuid": str(line_id),
                                "attribute_key": assumption.attribute_key,
                                "derived_or_default_value": assumption.derived_or_default_value,
                                "derivation_or_policy_id": assumption.derivation_or_policy_id,
                            }
                        )
                    ).hexdigest()
                    await cur.execute(
                        """
                        INSERT INTO public.demand_technical_assumptions (
                            tenant_id, assumption_id, quote_case_uuid, revision_label,
                            v_compliance, line_uuid, attribute_key,
                            derived_or_default_value, unit_code, derivation_or_policy_id,
                            disclosed_in_assumption_schedule, assumption_jcs_sha256
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            TRUE, %s
                        )
                        ON CONFLICT (tenant_id, assumption_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(asm_uuid),
                            str(quote_case_uuid),
                            revision_label,
                            int(v_compliance),
                            str(line_id),
                            assumption.attribute_key,
                            assumption.derived_or_default_value,
                            assumption.unit_code,
                            assumption.derivation_or_policy_id,
                            asm_sha,
                        ),
                    )

    async def load_compliance_evaluation(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_compliance: int,
    ) -> DeonticComplianceEvaluationResult | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMPLIANCE_PERSISTENCE")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT verdict_id, attribute_key, verdict_state, epistemic_regime,
                           wald_short_circuit_triggered, diagnostic_payload_json,
                           ex_barrier_disposition
                      FROM public.demand_compliance_verdicts
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND v_compliance = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, int(v_compliance)),
                )
                v_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT anomaly_id, line_uuid, anomaly_code, attention,
                           observed_raw_value, violated_bound_or_peer_ref,
                           source_span_ids, blocks_solver
                      FROM public.demand_toxic_input_anomalies
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND v_compliance = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, int(v_compliance)),
                )
                a_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT assumption_id, line_uuid, attribute_key,
                           derived_or_default_value, unit_code,
                           derivation_or_policy_id, assumption_jcs_sha256
                      FROM public.demand_technical_assumptions
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                       AND v_compliance = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label, int(v_compliance)),
                )
                t_rows = await cur.fetchall()

                if not v_rows and not a_rows and not t_rows:
                    return None

                verdicts: list[DeonticComplianceVerdict] = []
                ex_disps: list[tuple[str, IntrinsicSafetyBarrierDisposition]] = []
                wald = False
                req_assist = False
                req_rfi = False
                v_intake_basis = 0
                for vr in v_rows:
                    diag = _parse_json_obj(vr[5])
                    wald = wald or bool(vr[4])
                    req_assist = req_assist or bool(diag.get("requires_engineer_assist", False))
                    req_rfi = req_rfi or bool(diag.get("requires_buyer_rfi", False))
                    v_intake_basis = max(v_intake_basis, int(diag.get("v_intake_basis", 0)))
                    verdicts.append(
                        DeonticComplianceVerdict(
                            verdict_id=str(diag.get("verdict_id") or vr[0]),
                            clause_domain=str(vr[1]),
                            deontic_modality=DeonticModality(
                                str(diag.get("deontic_modality") or DeonticModality.SHALL.value)
                            ),
                            authority_stratum=str(diag.get("authority_stratum") or "T3A_PROJECT_SPEC_BOQ_GAD"),
                            compliance_regime=ComplianceRegime(str(vr[3])),
                            verdict_state=VerdictState(str(vr[2])),
                            summary_text=str(diag.get("summary_text") or ""),
                            source_span_ids=tuple(str(s) for s in (diag.get("source_span_ids") or ())),
                            counterexample_detail=(
                                str(diag["counterexample_detail"])
                                if diag.get("counterexample_detail") is not None
                                else None
                            ),
                        )
                    )
                    if vr[6] is not None:
                        ex_disps.append((str(vr[1]), IntrinsicSafetyBarrierDisposition(str(vr[6]))))

                anomalies = tuple(
                    ToxicInputAnomalyCard(
                        anomaly_id=str(ar[0]),
                        line_uuid=str(ar[1] or ""),
                        code=ToxicAnomalyCode(str(ar[2])),
                        attention=TrafficLightAttention(str(ar[3])),
                        observed_raw_value=str(ar[4]),
                        violated_bound_or_peer_ref=str(ar[5]),
                        source_span_ids=tuple(str(s) for s in (ar[6] or ())),
                        blocks_solver=bool(ar[7]),
                    )
                    for ar in a_rows
                )
                assumptions = tuple(
                    ExplicitTechnicalAssumptionRecord(
                        assumption_id=str(tr[0]),
                        line_uuid=str(tr[1]),
                        attribute_key=str(tr[2]),
                        derived_or_default_value=str(tr[3]),
                        unit_code=str(tr[4]) if tr[4] is not None else None,
                        derivation_or_policy_id=str(tr[5]),
                        disclosed_in_assumption_schedule=True,
                        assumption_jcs_sha256=str(tr[6]),
                    )
                    for tr in t_rows
                )
                return DeonticComplianceEvaluationResult(
                    v_intake_basis=v_intake_basis,
                    table_reports=(),
                    verdicts=tuple(verdicts),
                    assumptions=assumptions,
                    anomalies=anomalies,
                    ex_barrier_dispositions=tuple(ex_disps),
                    wald_short_circuit_triggered=wald,
                    requires_engineer_assist=req_assist or any(a.blocks_solver for a in anomalies),
                    requires_buyer_rfi=req_rfi,
                )

    # ------------------------------------------------------------------
    # CompliancePrecedenceRepositoryPort
    # ------------------------------------------------------------------

    async def upsert_case_party_graph(
        self,
        *,
        tenant_id: UUID,
        graph: CasePartyGraph,
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PARTY_GRAPH")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for p in graph.parties:
                    await cur.execute(
                        """
                        INSERT INTO public.demand_case_parties (
                            tenant_id, party_id, quote_case_uuid, party_role,
                            legal_name, country_iso2, tax_jurisdiction_subdivision_code,
                            tax_registration_id, partner_profile_id
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s
                        )
                        ON CONFLICT (tenant_id, quote_case_uuid, party_role) DO UPDATE
                           SET legal_name = EXCLUDED.legal_name,
                               country_iso2 = EXCLUDED.country_iso2,
                               tax_jurisdiction_subdivision_code = EXCLUDED.tax_jurisdiction_subdivision_code,
                               tax_registration_id = EXCLUDED.tax_registration_id,
                               partner_profile_id = EXCLUDED.partner_profile_id,
                               updated_at_utc = NOW()
                        """,
                        (
                            str(tenant_id),
                            str(p.party_id),
                            str(graph.quote_case_uuid),
                            p.party_role.value,
                            p.legal_name,
                            p.country_iso2.upper()[:2],
                            p.tax_jurisdiction_subdivision_code,
                            p.tax_registration_id,
                            str(p.partner_profile_id) if p.partner_profile_id is not None else None,
                        ),
                    )

    async def get_case_party_graph(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
    ) -> CasePartyGraph | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PARTY_GRAPH")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT party_id, party_role, legal_name, country_iso2,
                           tax_jurisdiction_subdivision_code, tax_registration_id,
                           partner_profile_id
                      FROM public.demand_case_parties
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                     ORDER BY party_role ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid)),
                )
                rows = await cur.fetchall()
                if not rows:
                    return None
                return CasePartyGraph(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    parties=tuple(
                        CasePartyNode(
                            party_id=UUID(str(r[0])),
                            party_role=CasePartyRole(str(r[1])),
                            legal_name=str(r[2]),
                            country_iso2=str(r[3]),
                            tax_jurisdiction_subdivision_code=str(r[4]) if r[4] is not None else None,
                            tax_registration_id=str(r[5]) if r[5] is not None else None,
                            partner_profile_id=UUID(str(r[6])) if r[6] is not None else None,
                        )
                        for r in rows
                    ),
                )

    async def append_supersession_receipts(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        receipts: tuple[AuthoritySupersessionReceipt, ...],
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_SUPERSESSION")
        if not receipts:
            return
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for rc in receipts:
                    await cur.execute(
                        """
                        INSERT INTO public.demand_authority_supersession_receipts (
                            tenant_id, receipt_id, quote_case_uuid, revision_label,
                            attribute_key, winning_tier, superseded_tier,
                            winning_clause_ref, superseded_clause_ref, waiver_code,
                            winning_value_canonical, superseded_value_canonical
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s
                        )
                        ON CONFLICT (tenant_id, receipt_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(rc.receipt_id),
                            str(quote_case_uuid),
                            revision_label,
                            rc.attribute_key,
                            int(rc.winning_tier),
                            int(rc.superseded_tier),
                            rc.winning_clause_ref,
                            rc.superseded_clause_ref,
                            rc.waiver_code,
                            rc.winning_value_canonical,
                            rc.superseded_value_canonical,
                        ),
                    )

    async def record_conflict_cards(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        cards: tuple[PrecedenceConflictAssistCard, ...],
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CONFLICTS")
        if not cards:
            return
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for card in cards:
                    core_json = canonicalize_jcs_bytes(
                        {
                            "bounds": [
                                [k, str(lo) if lo is not None else None, str(hi) if hi is not None else None]
                                for k, lo, hi in card.numeric_bounds_decimal
                            ],
                            "requires_engineer_pick": bool(card.requires_engineer_pick),
                        }
                    ).decode("utf-8")
                    await cur.execute(
                        """
                        INSERT INTO public.demand_conflict_resolutions (
                            tenant_id, conflict_id, quote_case_uuid, revision_label,
                            attribute_key, authority_tier, unsat_core_clause_refs,
                            unsat_core_json, recommended_strictest_meet_summary,
                            resolution_status
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s::jsonb, %s,
                            'OPEN_REQUIRES_ENGINEER_PICK'
                        )
                        ON CONFLICT (tenant_id, conflict_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(card.conflict_id),
                            str(quote_case_uuid),
                            revision_label,
                            card.attribute_key,
                            int(card.authority_tier),
                            list(card.unsat_core_clause_refs),
                            core_json,
                            card.recommended_strictest_meet_summary,
                        ),
                    )

    async def resolve_conflict_card(
        self,
        *,
        tenant_id: UUID,
        decision: ConflictResolutionDecision,
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CONFLICTS")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    UPDATE public.demand_conflict_resolutions
                       SET resolution_status = 'RESOLVED_BY_ENGINEER',
                           selected_clause_ref = %s,
                           rationale_note = %s,
                           resolved_by_entra_oid = %s,
                           resolved_token_uti = %s,
                           resolved_at_utc = %s
                     WHERE tenant_id = %s
                       AND conflict_id = %s
                    """,
                    (
                        decision.selected_clause_ref,
                        decision.rationale_note,
                        str(decision.resolved_by_entra_oid),
                        decision.resolved_token_uti,
                        decision.resolved_at_utc,
                        str(tenant_id),
                        str(decision.conflict_id),
                    ),
                )

    async def persist_commercial_handoff_items(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_terms: int,
        items: tuple[CommercialHandoffClausePointer, ...],
    ) -> None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMMERCIAL_HANDOFF")
        if not items:
            return
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for it in items:
                    channel = (
                        GtcClauseChannel.AMBIGUOUS_ABSTAINED_REVIEW.value
                        if int(it.classification_conf_bps) < 9_500
                        else GtcClauseChannel.COMMERCIAL_HANDOFF_TRAY.value
                    )
                    await cur.execute(
                        """
                        INSERT INTO public.demand_commercial_handoff_items (
                            tenant_id, handoff_item_id, quote_case_uuid, revision_label,
                            recorded_in_v_terms, clause_ref, clause_category, gtc_channel,
                            risk_severity, summary_text, require_explicit_deviation_table_copy,
                            suppress_local_agent_footer, source_anchor_id, classification_conf_bps
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s
                        )
                        ON CONFLICT (tenant_id, handoff_item_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            str(it.handoff_item_id),
                            str(quote_case_uuid),
                            revision_label,
                            max(0, int(v_terms)),
                            it.clause_ref,
                            it.clause_category,
                            channel,
                            it.risk_severity,
                            it.summary_text,
                            bool(it.require_explicit_deviation_table_copy),
                            bool(it.suppress_local_agent_footer),
                            str(it.source_anchor_id) if it.source_anchor_id is not None else None,
                            int(it.classification_conf_bps),
                        ),
                    )

    async def list_commercial_handoff_items(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> tuple[CommercialHandoffClausePointer, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMMERCIAL_HANDOFF")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT handoff_item_id, clause_ref, clause_category, risk_severity,
                           summary_text, require_explicit_deviation_table_copy,
                           suppress_local_agent_footer, source_anchor_id,
                           classification_conf_bps
                      FROM public.demand_commercial_handoff_items
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                rows = await cur.fetchall()
                return tuple(
                    CommercialHandoffClausePointer(
                        handoff_item_id=UUID(str(r[0])),
                        clause_ref=str(r[1]),
                        clause_category=str(r[2]),
                        risk_severity=str(r[3]),
                        summary_text=str(r[4]),
                        require_explicit_deviation_table_copy=bool(r[5]),
                        suppress_local_agent_footer=bool(r[6]),
                        source_anchor_id=UUID(str(r[7])) if r[7] is not None else None,
                        classification_conf_bps=int(r[8]),
                    )
                    for r in rows
                )


__all__ = ["PostgresDeonticComplianceRepositoryAdapter"]

"""Dual-Role 3-Mode Glassbox Copilot (`UPG-04`, `Q-SS-69`) & Interactive NL-to-Pill Studio Adapter (`Q-SS-25`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/5: Pure `httpx` + `jsonschema` Adapter over Azure AI Foundry (`southindia`, `75%` Live Demand Pool)]
- Is It a Sidecar?: NO (`0` auto-writes, `0` legacy Azure OpenAI env bypasses, `0` `25%` batch pool cross-grants, `<= 1500 bps` TPM sub-cap, `SUPPLY_SIDE` / `SUPPLY_MONTHLY_DELTA` FinOps attribution).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from decimal import Decimal
import json
import os
import re
import time
from uuid import UUID, uuid4

import httpx

from src.adapters.driven.catalog_ingestion.llm_triage_adapter import (
    WIRE_SCHEMA_SHA256,
    WIRE_TRIAGE_SCHEMA,
    _get_wire_validator,
)
from src.adapters.driven.catalog_ingestion.structural_triage_adapter import (
    StructuralDigestAndAnchorCorpusTriageAdapter,
    _collect_cited_lexoranks,
)
from src.core.contexts.catalog_stewardship.ingestion.brand_watermark_policy import resolve_cover_title
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    EvidenceBand,
    MarketScopeTag,
    ProposedArtifactSlice,
    SixDomainAuthorityVector,
    SliceAuthorityRole,
    SliceTopology,
    SourceTriageProposal,
    StewardTriageReproposalResult,
    compute_and_enforce_triage_invariants,
    extract_generative_slot_density_from_pages,
)

from src.core.contexts.catalog_stewardship.safety_engineering.brochure_constraint_drg import (
    BrochureConsequentAction,
    DecimalThresholdBucketSpec,
    FamilyBrochureConstraintBundle,
    verify_family_drg_checks_c4_and_c8,
)
from src.core.contexts.catalog_stewardship.studio_curation.steward_rule_studio import (
    ContinuousThresholdConditionPill,
    DiscreteSlotConditionPill,
    RuleSentencePillProjection,
    StewardRuleIntentKind,
    ThresholdOperator,
    classify_rule_intent_governance_lane,
    refine_disjoint_decimal_buckets,
)
from src.core.contexts.platform_operations.finops_calculator import (
    FinOpsCacheDisposition,
    FinOpsEconomicPlane,
    FinOpsLifecycleCohort,
    FinOpsUsagePulseInput,
)
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
    verify_orthogonal_extractor_and_critic_bindings,
)
from src.core.ports.driven.guild_specialist_ports import CatalogModelSlotRouterPort
from src.core.ports.driven.platform_vault_finops_worm_ports import FinOpsTelemetryPort
from src.core.ports.driven.studio_lifecycle_ports import (
    StewardRuleCopilotPort,
    SupplyGlassboxAdvisoryPort,
)
from src.core.shared_kernel.primitives import SlotEpistemicModality, TrafficLightAttention
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    CorpusCoverFrequencySnapshot,
    CoverAnchorCandidate,
    TenantCoverNoisePolicy,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.supply.supply_advisory_contracts import (
    ABSTAINED_UNVERIFIED_SUMMARY,
    AdvisoryActorRole,
    AdvisoryContractErrorCode,
    AdvisoryGroundingStatus,
    AdvisoryModelSlotCode,
    AdvisoryNormativeCitationDto,
    AdvisoryPoolBulkheadViolationError,
    AdvisoryQuotaPoolCode,
    CopilotQuotaSubCapPolicy,
    LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
    SupplyAdvisoryMode,
    SupplyAdvisoryResponseDto,
    SupplySpatialCitationDto,
    assert_role_allowed_for_advisory_mode,
    assert_zero_batch_pool_cross_grant,
    enforce_advisory_grounding_and_abstain,
)
from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
)

_DEFAULT_FOUNDRY_API_VERSION: str = "2024-10-21"
_COGNITIVE_SERVICES_SCOPE: str = "https://cognitiveservices.azure.com/.default"

_NUM_THRESHOLD_RE = re.compile(
    r"(?i)(above|over|exceeding|greater\s+than|at\s+least|below|under|less\s+than|<=|>=|<|>)\s*(-?\d+(?:\.\d+)?)\s*(mm|°c|c|bar|kg/cm2)?"
)
_WALL1_CURRENCY_RE = re.compile(
    r"(?i)(\b(?:INR|USD|EUR|GBP|AED)\b|\bRs\.?\s*[0-9]|[₹€£]|\$\s*[0-9])"
)

_COPILOT_ADVISORY_WIRE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "answer_summary": {"type": "string"},
        "cited_spatial_indices": {"type": "array", "items": {"type": "integer"}},
        "cited_normative_indices": {"type": "array", "items": {"type": "integer"}},
        "suggested_overlay_draft_json": {"type": ["string", "null"]},
        "what_if_prefill_json": {"type": ["string", "null"]},
    },
    "required": [
        "answer_summary",
        "cited_spatial_indices",
        "cited_normative_indices",
        "suggested_overlay_draft_json",
        "what_if_prefill_json",
    ],
    "additionalProperties": False,
}


def _parse_spatial_snapshot(hydrated_anchor_context_json: str) -> tuple[SupplySpatialCitationDto, ...]:
    if not hydrated_anchor_context_json or not hydrated_anchor_context_json.strip():
        return ()
    raw = json.loads(hydrated_anchor_context_json)
    items = raw.get("anchors") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return ()
    out: list[SupplySpatialCitationDto] = []
    for item in items:
        if isinstance(item, dict):
            out.append(SupplySpatialCitationDto(**item))
    return tuple(out)


def _parse_normative_snapshot(hydrated_normative_pack_json: str) -> tuple[AdvisoryNormativeCitationDto, ...]:
    if not hydrated_normative_pack_json or not hydrated_normative_pack_json.strip():
        return ()
    raw = json.loads(hydrated_normative_pack_json)
    items = raw.get("normative_clauses") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return ()
    out: list[AdvisoryNormativeCitationDto] = []
    for item in items:
        if isinstance(item, dict):
            out.append(AdvisoryNormativeCitationDto(**item))
    return tuple(out)


class AzureFoundryStewardCopilotAdapter(SupplyGlassboxAdvisoryPort, StewardRuleCopilotPort):
    """`75%`-Live-Pool Dual-Role 3-Mode Glassbox Copilot & NL-to-Pill Adapter (`UPG-04`)."""

    def __init__(
        self,
        model_router: CatalogModelSlotRouterPort | None = None,
        *,
        finops_port: FinOpsTelemetryPort | None = None,
        sub_cap_policy: CopilotQuotaSubCapPolicy | None = None,
        endpoint_url: str | None = None,
        api_key: str | None = None,
        api_version: str = _DEFAULT_FOUNDRY_API_VERSION,
        bearer_token_provider: Callable[[], Awaitable[str]] | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: int = 45,
    ) -> None:
        self._router = model_router
        self._finops_port = finops_port
        self._sub_cap_policy = sub_cap_policy or CopilotQuotaSubCapPolicy()
        raw_ep = endpoint_url
        if raw_ep is None:
            raw_ep = (
                os.environ.get("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
                or os.environ.get("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
                or os.environ.get("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
            )
        self._endpoint_url = (raw_ep or "").strip().rstrip("/")
        self._api_key = (api_key if api_key is not None else os.environ.get("AZURE_FOUNDRY_API_KEY", "")).strip()
        self._api_version = api_version.strip() or _DEFAULT_FOUNDRY_API_VERSION
        self._bearer_token_provider = bearer_token_provider
        self._http_transport = http_transport
        self._timeout_seconds = int(timeout_seconds)
        self._aad_credential: object | None = None
        self._window_usage_by_tenant: dict[UUID, tuple[int, int, int]] = {}

    async def close(self) -> None:
        cred = self._aad_credential
        self._aad_credential = None
        if cred is not None:
            close_fn = getattr(cred, "close", None)
            if callable(close_fn):
                res = close_fn()
                if res is not None and hasattr(res, "__await__"):
                    await res

    def _require_router(self) -> CatalogModelSlotRouterPort:
        if self._router is None:
            raise ValueError("MODEL_ROUTER_REQUIRED_FOR_COPILOT")
        return self._router

    async def _resolve_demand_live_bindings(
        self,
        tenant_id: UUID,
    ) -> tuple[ModelSlotBindingSpec, ModelSlotBindingSpec]:
        router = self._require_router()
        vision_primary = await router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        primary = await router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        critic = await router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        for b in (vision_primary, primary, critic):
            if b.plane_quota_pool is not PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL:
                raise AdvisoryPoolBulkheadViolationError(
                    f"{AdvisoryContractErrorCode.BATCH_POOL_CROSS_GRANT_FORBIDDEN}: "
                    "Copilot must strictly execute on DEMAND_LIVE_75PCT_POOL."
                )
        assert_zero_batch_pool_cross_grant(
            quota_pool=AdvisoryQuotaPoolCode.INTERACTIVE_LIVE_75_PCT,
            plane_quota_pool_code=LIVE_DEMAND_PLANE_QUOTA_POOL_NAME,
            model_slot_used=AdvisoryModelSlotCode.SLOT_3_FRONTIER_GRAMMAR_PRIMARY.value,
        )
        verify_orthogonal_extractor_and_critic_bindings(
            vision_primary=vision_primary,
            compiler_primary=primary,
            critic_slot=critic,
        )
        return (primary, critic)

    def _check_and_reserve_sub_cap(
        self,
        tenant_id: UUID,
        *,
        requested_prompt_tokens: int,
        requested_completion_tokens: int,
        live_pool_total_tpm: int,
    ) -> None:
        minute_bucket = int(time.monotonic() // 60)
        prev_bucket, used_tpm, used_rpm = self._window_usage_by_tenant.get(tenant_id, (minute_bucket, 0, 0))
        if prev_bucket != minute_bucket:
            used_tpm, used_rpm = 0, 0
        self._sub_cap_policy.assert_within_sub_cap(
            requested_prompt_tokens=requested_prompt_tokens,
            requested_completion_tokens=requested_completion_tokens,
            current_window_tpm_used=used_tpm,
            current_window_rpm_used=used_rpm,
            live_pool_total_tpm=live_pool_total_tpm,
        )
        self._window_usage_by_tenant[tenant_id] = (
            minute_bucket,
            used_tpm + requested_prompt_tokens + requested_completion_tokens,
            used_rpm + 1,
        )

    async def _auth_headers(self, w3c_traceparent: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if w3c_traceparent:
            headers["traceparent"] = w3c_traceparent
        if self._bearer_token_provider is not None:
            token = await self._bearer_token_provider()
            headers["Authorization"] = f"Bearer {token.strip()}"
            return headers
        if self._api_key:
            headers["api-key"] = self._api_key
            return headers
        from azure.identity.aio import DefaultAzureCredential

        if self._aad_credential is None:
            self._aad_credential = DefaultAzureCredential()
        get_tok = getattr(self._aad_credential, "get_token")
        tok = await get_tok(_COGNITIVE_SERVICES_SCOPE)
        headers["Authorization"] = f"Bearer {tok.token}"
        return headers

    def _build_url(self, binding: ModelSlotBindingSpec) -> str:
        base = self._endpoint_url
        if "deployments/" in base and "chat/completions" in base:
            return base
        return f"{base}/openai/deployments/{binding.deployment_name}/chat/completions?api-version={self._api_version}"

    async def _record_finops(
        self,
        *,
        advisory_event_id: UUID,
        tenant_id: UUID,
        advisory_mode: SupplyAdvisoryMode,
        rate_card_id: str,
        cache_disposition: FinOpsCacheDisposition,
        http_status_code: int,
        latency_ms: int,
        prompt_tokens: int,
        completion_tokens: int,
        w3c_traceparent: str | None,
    ) -> None:
        if self._finops_port is None:
            return
        trace_id = "0" * 32
        span_id = "0" * 16
        if w3c_traceparent and "-" in w3c_traceparent:
            parts = w3c_traceparent.split("-")
            if len(parts) >= 3 and len(parts[1]) == 32 and len(parts[2]) == 16:
                trace_id, span_id = parts[1], parts[2]
        await self._finops_port.record_usage_pulse_autocommit(
            FinOpsUsagePulseInput(
                usage_event_id=advisory_event_id,
                tenant_id=tenant_id,
                idempotency_call_key=f"supply-copilot:{advisory_event_id}",
                economic_plane=FinOpsEconomicPlane.SUPPLY_SIDE,
                lifecycle_cohort=FinOpsLifecycleCohort.SUPPLY_MONTHLY_DELTA,
                operation_stage=f"W7_GLASSBOX_COPILOT:{advisory_mode.value}",
                cache_disposition=cache_disposition,
                w3c_trace_id=trace_id,
                w3c_span_id=span_id,
                rate_card_id=rate_card_id,
                http_status_code=http_status_code,
                latency_ms=max(0, latency_ms),
                input_tokens_uncached=max(0, prompt_tokens),
                output_tokens=max(0, completion_tokens),
            )
        )

    async def answer_grounded_advisory_async(
        self,
        *,
        tenant_id: UUID,
        actor_role: AdvisoryActorRole | str,
        advisory_mode: SupplyAdvisoryMode,
        family_code: str | None,
        question_text: str,
        hydrated_anchor_context_json: str,
        hydrated_normative_pack_json: str,
        w3c_traceparent: str | None = None,
    ) -> SupplyAdvisoryResponseDto:
        advisory_event_id = uuid4()
        role_enum = (
            actor_role
            if isinstance(actor_role, AdvisoryActorRole)
            else AdvisoryActorRole(str(actor_role))
        )
        assert_role_allowed_for_advisory_mode(role_enum, advisory_mode)
        anchor_snapshot = _parse_spatial_snapshot(hydrated_anchor_context_json)
        normative_snapshot = _parse_normative_snapshot(hydrated_normative_pack_json)

        primary_binding, critic_binding = await self._resolve_demand_live_bindings(tenant_id)
        critic_slot_used = (
            critic_binding.logical_slot.value
            if self._sub_cap_policy.allow_orthogonal_critic_pass
            else None
        )

        # Fail closed cleanly to UNVERIFIED_ABSTAIN when required evidence snapshots are empty.
        if not anchor_snapshot or (
            advisory_mode is SupplyAdvisoryMode.SAFETY_ENVELOPE_AND_STANDARDS_AUDIT
            and not normative_snapshot
        ):
            await self._record_finops(
                advisory_event_id=advisory_event_id,
                tenant_id=tenant_id,
                advisory_mode=advisory_mode,
                rate_card_id=primary_binding.rate_card_id,
                cache_disposition=FinOpsCacheDisposition.CACHE_HIT_AVOIDED,
                http_status_code=200,
                latency_ms=0,
                prompt_tokens=0,
                completion_tokens=0,
                w3c_traceparent=w3c_traceparent,
            )
            return enforce_advisory_grounding_and_abstain(
                advisory_event_id=advisory_event_id,
                actor_role=role_enum,
                advisory_mode=advisory_mode,
                answer_summary=ABSTAINED_UNVERIFIED_SUMMARY,
                candidate_citations=(),
                hydrated_anchor_snapshot=anchor_snapshot,
                candidate_normative_citations=(),
                hydrated_normative_snapshot=normative_snapshot,
                model_slot_used=primary_binding.logical_slot.value,
                critic_slot_used=critic_slot_used,
            )

        est_prompt_tokens = max(
            1,
            min(
                self._sub_cap_policy.copilot_max_prompt_tokens,
                (len(question_text) + len(hydrated_anchor_context_json) + len(hydrated_normative_pack_json)) // 4,
            ),
        )
        self._check_and_reserve_sub_cap(
            tenant_id,
            requested_prompt_tokens=est_prompt_tokens,
            requested_completion_tokens=min(512, self._sub_cap_policy.copilot_max_completion_tokens),
            live_pool_total_tpm=primary_binding.tpm_quota_limit,
        )

        if not self._endpoint_url and self._http_transport is None:
            return enforce_advisory_grounding_and_abstain(
                advisory_event_id=advisory_event_id,
                actor_role=role_enum,
                advisory_mode=advisory_mode,
                answer_summary=ABSTAINED_UNVERIFIED_SUMMARY,
                candidate_citations=(),
                hydrated_anchor_snapshot=anchor_snapshot,
                candidate_normative_citations=(),
                hydrated_normative_snapshot=normative_snapshot,
                model_slot_used=primary_binding.logical_slot.value,
                critic_slot_used=critic_slot_used,
            )

        started_ms = int(time.monotonic() * 1000)
        client_kwargs: dict[str, object] = {"timeout": self._timeout_seconds}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport
        headers = await self._auth_headers(w3c_traceparent)
        user_payload = {
            "advisory_mode": advisory_mode.value,
            "actor_role": role_enum.value,
            "family_code": family_code,
            "question_text": question_text,
            "anchors": [
                {
                    "index": idx,
                    "source_document_id": anc.source_document_id,
                    "page_number": anc.page_number,
                    "verbatim_excerpt": anc.verbatim_excerpt,
                }
                for idx, anc in enumerate(anchor_snapshot)
            ],
            "normative_clauses": [
                {
                    "index": idx,
                    "vertical_slug": nc.vertical_slug,
                    "component_file": nc.component_file,
                    "clause_ref": nc.clause_ref,
                    "verbatim_clause_excerpt": nc.verbatim_clause_excerpt,
                }
                for idx, nc in enumerate(normative_snapshot)
            ],
        }
        payload: dict[str, object] = {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are the Supply-Side Glassbox Advisory Copilot (`0` auto-writes, `0` prices/currency). "
                        "Cite exact spatial anchor indices and normative clause indices from the supplied snapshot only."
                    ),
                },
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, sort_keys=True)},
            ],
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "supply_glassbox_advisory_v1",
                    "strict": True,
                    "schema": _COPILOT_ADVISORY_WIRE_SCHEMA,
                },
            },
        }
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(self._build_url(primary_binding), headers=headers, json=payload)
        elapsed_ms = int(time.monotonic() * 1000) - started_ms
        if resp.status_code >= 400:
            await self._record_finops(
                advisory_event_id=advisory_event_id,
                tenant_id=tenant_id,
                advisory_mode=advisory_mode,
                rate_card_id=primary_binding.rate_card_id,
                cache_disposition=FinOpsCacheDisposition.BILLED_CLOUD_CALL,
                http_status_code=resp.status_code,
                latency_ms=elapsed_ms,
                prompt_tokens=est_prompt_tokens,
                completion_tokens=0,
                w3c_traceparent=w3c_traceparent,
            )
            return enforce_advisory_grounding_and_abstain(
                advisory_event_id=advisory_event_id,
                actor_role=role_enum,
                advisory_mode=advisory_mode,
                answer_summary=ABSTAINED_UNVERIFIED_SUMMARY,
                candidate_citations=(),
                hydrated_anchor_snapshot=anchor_snapshot,
                candidate_normative_citations=(),
                hydrated_normative_snapshot=normative_snapshot,
                model_slot_used=primary_binding.logical_slot.value,
                critic_slot_used=critic_slot_used,
            )

        envelope = resp.json()
        usage = envelope.get("usage") if isinstance(envelope.get("usage"), dict) else {}
        actual_prompt = int(usage.get("prompt_tokens") or est_prompt_tokens)
        actual_completion = int(usage.get("completion_tokens") or 0)
        await self._record_finops(
            advisory_event_id=advisory_event_id,
            tenant_id=tenant_id,
            advisory_mode=advisory_mode,
            rate_card_id=primary_binding.rate_card_id,
            cache_disposition=FinOpsCacheDisposition.BILLED_CLOUD_CALL,
            http_status_code=resp.status_code,
            latency_ms=elapsed_ms,
            prompt_tokens=actual_prompt,
            completion_tokens=actual_completion,
            w3c_traceparent=w3c_traceparent,
        )

        choice = envelope["choices"][0]
        raw_content = str((choice.get("message") or {}).get("content") or "").strip()
        try:
            parsed = json.loads(raw_content)
        except ValueError:
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}

        sp_indices = parsed.get("cited_spatial_indices")
        cand_sp = tuple(
            anchor_snapshot[int(idx)]
            for idx in (sp_indices if isinstance(sp_indices, list) else [])
            if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < len(anchor_snapshot)
        )
        nm_indices = parsed.get("cited_normative_indices")
        cand_nm = tuple(
            normative_snapshot[int(idx)]
            for idx in (nm_indices if isinstance(nm_indices, list) else [])
            if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < len(normative_snapshot)
        )

        raw_draft = parsed.get("suggested_overlay_draft_json")
        raw_prefill = parsed.get("what_if_prefill_json")
        return enforce_advisory_grounding_and_abstain(
            advisory_event_id=advisory_event_id,
            actor_role=role_enum,
            advisory_mode=advisory_mode,
            answer_summary=str(parsed.get("answer_summary") or ABSTAINED_UNVERIFIED_SUMMARY),
            candidate_citations=cand_sp,
            hydrated_anchor_snapshot=anchor_snapshot,
            candidate_normative_citations=cand_nm,
            hydrated_normative_snapshot=normative_snapshot,
            suggested_overlay_draft_json=str(raw_draft) if isinstance(raw_draft, str) else None,
            what_if_prefill_json=str(raw_prefill) if isinstance(raw_prefill, str) else None,
            model_slot_used=primary_binding.logical_slot.value,
            critic_slot_used=critic_slot_used,
        )

    async def draft_pills_from_natural_language(
        self,
        *,
        tenant_id: UUID,
        family_code: str,
        plain_english_instruction: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        allowed_numeric_vars: Mapping[str, str],
        w3c_traceparent: str | None = None,
    ) -> RuleSentencePillProjection:
        """Interactive Studio NL-to-Pill projection strictly quarantined on `75%` Live Demand Pool (`UPG-04`)."""
        fam_up = family_code.strip().upper()
        text = plain_english_instruction.strip()
        if not text:
            raise ValueError("Plain-English instruction cannot be empty.")

        primary_binding, _ = await self._resolve_demand_live_bindings(tenant_id)
        est_tokens = max(1, min(self._sub_cap_policy.copilot_max_prompt_tokens, len(text) // 4 + 32))
        self._check_and_reserve_sub_cap(
            tenant_id,
            requested_prompt_tokens=est_tokens,
            requested_completion_tokens=min(256, self._sub_cap_policy.copilot_max_completion_tokens),
            live_pool_total_tpm=primary_binding.tpm_quota_limit,
        )
        await self._record_finops(
            advisory_event_id=uuid4(),
            tenant_id=tenant_id,
            advisory_mode=SupplyAdvisoryMode.BROCHURE_IDENTITY_AND_LEXICON_AUDIT,
            rate_card_id=primary_binding.rate_card_id,
            cache_disposition=FinOpsCacheDisposition.CACHE_HIT_AVOIDED,
            http_status_code=200,
            latency_ms=0,
            prompt_tokens=est_tokens,
            completion_tokens=0,
            w3c_traceparent=w3c_traceparent,
        )

        low = text.lower()
        has_negation_except = any(tok in low for tok in ("except ", "unless ", "excluding "))

        intent = StewardRuleIntentKind.ADD_MANDATORY_NOTE_OR_OPTION
        if any(k in low for k in ("block ", "forbid", "veto", "incompatible", "do not allow")):
            intent = StewardRuleIntentKind.BLOCK_INCOMPATIBLE_COMBO
        elif any(k in low for k in ("clamp", "max temp", "maximum temp", "<=", "not exceed", "limit temp")):
            if "include" not in low and "bracket" not in low:
                intent = StewardRuleIntentKind.CLAMP_PROCESS_OR_SPAN_BOUND
        elif any(k in low for k in ("companion", "attach ")):
            intent = StewardRuleIntentKind.REQUIRE_COMPANION_INSTRUMENT
        elif any(k in low for k in ("on request", "consult factory", "custom coating", "escape")):
            intent = StewardRuleIntentKind.INVITE_CUSTOM_ESCAPE_O

        slot_pills: list[DiscreteSlotConditionPill] = []
        for slot_id, toks in closed_slot_domains.items():
            matched: list[str] = [
                str(t)
                for t in toks
                if re.search(rf"\b{re.escape(str(t))}\b", text, flags=re.IGNORECASE)
            ]
            if matched:
                slot_pills.append(
                    DiscreteSlotConditionPill(
                        slot_id=slot_id,
                        is_negated_except=has_negation_except,
                        selected_tokens=tuple(matched),
                    )
                )

        threshold_pills: list[ContinuousThresholdConditionPill] = []
        m_th = _NUM_THRESHOLD_RE.search(text)
        if m_th:
            op_raw = m_th.group(1).lower()
            val_dec = Decimal(m_th.group(2))
            unit_raw = (m_th.group(3) or "mm").strip()
            if unit_raw.lower() in ("c", "°c"):
                unit_sym = "°C"
                var_key = next((k for k in allowed_numeric_vars if "temp" in k), "operating_temp_c")
            elif "bar" in unit_raw.lower() or "kg" in unit_raw.lower():
                unit_sym = "bar"
                var_key = next((k for k in allowed_numeric_vars if "press" in k), "operating_pressure_bar")
            else:
                unit_sym = "mm"
                var_key = next((k for k in allowed_numeric_vars if "cc" in k or "center" in k), "center_to_center_mm")

            if op_raw in (">=", "at least"):
                op = ThresholdOperator.GTE
            elif op_raw in ("<=",) or "not exceed" in low:
                op = ThresholdOperator.LTE
            elif op_raw in ("<", "below", "under", "less than"):
                op = ThresholdOperator.LT
            else:
                op = ThresholdOperator.GT

            threshold_pills.append(
                ContinuousThresholdConditionPill(
                    source_var_key=var_key,
                    operator=op,
                    threshold_value=val_dec,
                    unit_symbol=unit_sym,
                )
            )

        consequent = text
        if "," in text:
            tail = text.split(",", 1)[1].strip()
            if tail:
                consequent = tail
        if intent is StewardRuleIntentKind.CLAMP_PROCESS_OR_SPAN_BOUND and threshold_pills:
            consequent = f"MAX_{threshold_pills[0].source_var_key.upper()}={threshold_pills[0].threshold_value}"

        elig_substrates: tuple[str, ...] = ()
        if intent is StewardRuleIntentKind.INVITE_CUSTOM_ESCAPE_O:
            moc_slot = next(iter(closed_slot_domains.values()), ("S",))
            elig_substrates = tuple(str(x) for x in moc_slot[:2]) or ("S",)

        blame_slots = tuple(p.slot_id for p in slot_pills) or (
            (next(iter(closed_slot_domains.keys())),) if closed_slot_domains else ("primary_slot",)
        )

        pill = RuleSentencePillProjection(
            family_code=fam_up,
            intent_kind=intent,
            slot_conditions=tuple(slot_pills),
            threshold_conditions=tuple(threshold_pills),
            consequent_note_or_token=consequent,
            target_or_blame_slot_ids=blame_slots,
            eligible_substrate_tokens=elig_substrates,
            adds_mandatory_slot_token=False,
        )

        classify_rule_intent_governance_lane(pill)
        self._verify_pill_against_c4_c8(pill, closed_slot_domains, tenant_id)
        return pill

    @staticmethod
    def _verify_pill_against_c4_c8(
        pill: RuleSentencePillProjection,
        closed_slot_domains: Mapping[str, Sequence[str]],
        anchor_seed: UUID,
    ) -> None:
        norm_domains: dict[str, tuple[str, ...]] = {
            k: tuple(str(x) for x in v) for k, v in closed_slot_domains.items() if v
        }
        if not norm_domains:
            norm_domains = {"primary_slot": ("STD", "ALT")}

        bucketers: list[DecimalThresholdBucketSpec] = []
        axes: list[tuple[str, tuple[str, ...]]] = []
        cond_vec: list[str] = []

        for sp in pill.slot_conditions:
            if sp.slot_id in norm_domains:
                dom = norm_domains[sp.slot_id]
                axes.append((sp.slot_id, dom))
                if sp.is_negated_except:
                    non_exc = [t for t in dom if t not in sp.selected_tokens]
                    cond_vec.append(non_exc[0] if non_exc else "*")
                else:
                    cond_vec.append(sp.selected_tokens[0] if sp.selected_tokens else "*")

        for idx, tp in enumerate(pill.threshold_conditions):
            buckets = refine_disjoint_decimal_buckets((), tp.threshold_value, tp.operator)
            b_col = f"fact_band_{idx}"
            bucketers.append(
                DecimalThresholdBucketSpec(
                    fact_column_key=b_col,
                    source_var_key=tp.source_var_key,
                    unit_symbol=tp.unit_symbol,
                    missing_token="UNSPEC",
                    buckets=buckets,
                    anchor_id=anchor_seed,
                )
            )
            axes.append((b_col, tuple(["UNSPEC", *(b.bucket_token for b in buckets)])))
            cond_vec.append(buckets[-1].bucket_token)

        if not axes:
            first_k, first_dom = next(iter(norm_domains.items()))
            axes.append((first_k, first_dom))
            cond_vec.append(first_dom[0])

        act = (
            BrochureConsequentAction.VETO_COMBINATION.value
            if pill.intent_kind is StewardRuleIntentKind.BLOCK_INCOMPATIBLE_COMBO
            else BrochureConsequentAction.EMIT_MANDATORY_NOTE.value
        )
        tbl = DeclarativeDecisionTableAST(
            table_id=f"DT-STUDIO-{pill.family_code}",
            hit_policy=DecisionHitPolicy.COLLECT_SET,
            input_axes=tuple(axes),
            rules=(
                DeclarativeDecisionRule(
                    rule_id="R_STUDIO_1",
                    condition_vector=tuple(cond_vec),
                    output_modality=SlotEpistemicModality.DETERMINISTIC_PHYSICS_DERIVED,
                    output_attention=TrafficLightAttention.AMBER,
                    action_code=act,
                    extra_outputs=(("note", pill.consequent_note_or_token),),
                ),
            ),
        )
        bundle = FamilyBrochureConstraintBundle(
            family_code=pill.family_code,
            slot_domains=norm_domains,
            fact_bucketers=tuple(bucketers),
            linear_guards=(),
            companion_laws=(),
            veto_drg=tbl if pill.intent_kind is StewardRuleIntentKind.BLOCK_INCOMPATIBLE_COMBO else None,
            clamp_drg=None,
            obligation_drg=tbl if pill.intent_kind is not StewardRuleIntentKind.BLOCK_INCOMPATIBLE_COMBO else None,
            rule_blame_by_code={"R_STUDIO_1": pill.target_or_blame_slot_ids},
        )
        ok, errs = verify_family_drg_checks_c4_and_c8(bundle)
        if not ok:
            raise ValueError(f"COPILOT_CEGAR_VERIFICATION_FAILED:{errs}")

    async def propose_steward_triage_reproposal_async(
        self,
        *,
        tenant_id: UUID,
        job_id: UUID,
        digest: ArtifactTriageDigestInput,
        current_proposal: SourceTriageProposal | None,
        steward_instruction: str,
        w3c_traceparent: str | None = None,
    ) -> StewardTriageReproposalResult:
        """Bounded 75% Demand-pool Steward 'Ask / Re-propose' loop with 0 auto-writes (`CLAIM-FR08-08`)."""
        clean_instr = steward_instruction.strip()
        if len(clean_instr) < 3 or len(clean_instr) > 1200:
            raise ValueError("STEWARD_INSTRUCTION_LENGTH_OUT_OF_RANGE")
        if _WALL1_CURRENCY_RE.search(clean_instr):
            raise ValueError("WALL1_COMMERCIAL_CURRENCY_FORBIDDEN_IN_TRIAGE_INSTRUCTION")

        advisory_event_id = uuid4()
        traceparent, trace_id, _ = parse_or_mint_w3c_trace_ids(w3c_traceparent)
        primary_binding, _critic_binding = await self._resolve_demand_live_bindings(tenant_id)
        model_slot_used = primary_binding.logical_slot.value

        page_snippets = [
            {
                "unit_index": p.unit_index,
                "optical_conf_bps": p.optical_conf_bps,
                "ordering_box_count": p.ordering_box_count,
                "spec_table_count": p.spec_table_count,
                "heading_lines": list(p.heading_lines[:6]),
                "anchors": [
                    {
                        "block_lexorank": a.block_lexorank,
                        "anchor_kind": a.anchor_kind,
                        "preview": a.markdown_preview[:240],
                    }
                    for a in p.anchors[:8]
                ],
                "excerpt": p.full_text_excerpt[:600],
            }
            for p in digest.pages[:32]
        ]
        prior_slices_json = [
            {
                "target_family_code": sl.target_family_code,
                "variant_partition_key": sl.variant_partition_key,
                "slice_role": sl.slice_role.value,
                "slice_topology": sl.slice_topology.value,
                "unit_indices": list(sl.unit_indices),
                "rationale_summary": sl.rationale_summary,
            }
            for sl in (current_proposal.proposed_slices if current_proposal is not None else ())
        ]
        user_content = json.dumps(
            {
                "steward_instruction": clean_instr,
                "original_filename": digest.original_filename,
                "total_units": digest.total_units,
                "known_existing_families": sorted(digest.basis_family_epochs.keys()),
                "current_proposal_band": (
                    current_proposal.evidence_band.value if current_proposal is not None else None
                ),
                "current_slices": prior_slices_json,
                "pages": page_snippets,
            },
            ensure_ascii=False,
        )

        est_prompt_tokens = max(
            1,
            min(self._sub_cap_policy.copilot_max_prompt_tokens, len(user_content) // 4),
        )
        self._check_and_reserve_sub_cap(
            tenant_id,
            requested_prompt_tokens=est_prompt_tokens,
            requested_completion_tokens=min(900, self._sub_cap_policy.copilot_max_completion_tokens),
            live_pool_total_tpm=primary_binding.tpm_quota_limit,
        )

        if not self._endpoint_url and self._http_transport is None:
            fallback_prop = (
                current_proposal
                if current_proposal is not None
                else StructuralDigestAndAnchorCorpusTriageAdapter().propose_triage_sync(digest)
            )
            await self._record_finops(
                advisory_event_id=advisory_event_id,
                tenant_id=tenant_id,
                advisory_mode=SupplyAdvisoryMode.TRIAGE_STEWARD_REPROPOSAL_AUDIT,
                rate_card_id=primary_binding.rate_card_id,
                cache_disposition=FinOpsCacheDisposition.CACHE_HIT_AVOIDED,
                http_status_code=200,
                latency_ms=0,
                prompt_tokens=0,
                completion_tokens=0,
                w3c_traceparent=traceparent,
            )
            rat = (
                fallback_prop.triage_rationale_summary
                or (fallback_prop.proposed_slices[0].rationale_summary if fallback_prop.proposed_slices else "")
                or "Deterministic structural triage draft (offline advisory fallback; click Save & Approve to commit)."
            )
            return StewardTriageReproposalResult(
                advisory_event_id=advisory_event_id,
                job_id=str(job_id),
                artifact_id=digest.artifact_id,
                triage_tier="TIER_A",
                model_slot_used=model_slot_used,
                model_deployment_name=primary_binding.deployment_name,
                answer_summary=rat[:600],
                triage_rationale_summary=rat[:600],
                proposed_slices=fallback_prop.proposed_slices,
                evidence_band=fallback_prop.evidence_band,
                is_multi_family_compendium_split=fallback_prop.is_multi_family_compendium_split,
                has_lexical_typo_correction=fallback_prop.has_lexical_typo_correction,
                has_authority_conflict_with_existing=fallback_prop.has_authority_conflict_with_existing,
                zero_auto_write_attested=True,
                w3c_trace_id=trace_id,
                prompt_tokens=0,
                completion_tokens=0,
                rate_card_id=primary_binding.rate_card_id,
            )

        system_prompt = (
            "You are Stage W5 Steward Triage Copilot operating on the 75% Live Demand Pool. "
            "Follow the Steward instruction strictly, respond ONLY matching the closed JSON schema, "
            "keep unit_indices 1-indexed strictly increasing within 1..total_units, include block citations, "
            "and zero commercial/currency terms (Wall 1 technical offer only)."
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
        started_ms = int(time.monotonic() * 1000)
        client_kwargs: dict[str, object] = {"timeout": self._timeout_seconds}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport
        headers = await self._auth_headers(traceparent)
        wire_validator = _get_wire_validator()

        parsed: dict[str, object] | None = None
        prompt_tokens = 0
        completion_tokens = 0
        deployment_seen = primary_binding.deployment_name
        last_status = 200
        async with httpx.AsyncClient(**client_kwargs) as client:  # type: ignore[arg-type]
            for attempt in range(3):
                body = {
                    "messages": messages,
                    "temperature": 0,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "source_triage_proposal_v1",
                            "strict": True,
                            "schema": WIRE_TRIAGE_SCHEMA,
                        },
                    },
                }
                resp = await client.post(
                    self._build_url(primary_binding),
                    headers=headers,
                    json=body,
                )
                last_status = resp.status_code
                if resp.status_code >= 400:
                    raise RuntimeError(f"ADVISORY_TRIAGE_UPSTREAM_HTTP_{resp.status_code}")
                env = resp.json()
                deployment_seen = str(env.get("model") or primary_binding.deployment_name)
                usage = env.get("usage") or {}
                prompt_tokens += int(usage.get("prompt_tokens") or 0)
                completion_tokens += int(usage.get("completion_tokens") or 0)
                choice = env["choices"][0]
                if str(choice.get("finish_reason") or "") == "length":
                    raise RuntimeError("ADVISORY_TRIAGE_TRUNCATED_RESPONSE")
                msg = choice.get("message") or {}
                if msg.get("refusal"):
                    raise ValueError("ADVISORY_TRIAGE_POLICY_REFUSAL")
                raw_content = str(msg.get("content") or "").strip()
                try:
                    cand = json.loads(raw_content)
                except ValueError as json_exc:
                    if attempt < 2:
                        messages.append({"role": "assistant", "content": raw_content})
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Repair JSON syntax ({json_exc}) and match WIRE_TRIAGE_SCHEMA strictly.",
                            }
                        )
                        continue
                    raise ValueError(f"ADVISORY_TRIAGE_INVALID_JSON:{json_exc}") from json_exc
                schema_errs = sorted(wire_validator.iter_errors(cand), key=lambda e: list(e.path))  # type: ignore[attr-defined]
                if schema_errs:
                    if attempt < 2:
                        first_err = schema_errs[0]
                        messages.append({"role": "assistant", "content": raw_content})
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Schema error at {list(first_err.path)}: {first_err.message}. Return strict JSON.",
                            }
                        )
                        continue
                    raise ValueError(f"ADVISORY_TRIAGE_SCHEMA_VIOLATION:{schema_errs[0].message}")
                parsed = cand
                break

        latency_ms = max(0, int(time.monotonic() * 1000) - started_ms)
        await self._record_finops(
            advisory_event_id=advisory_event_id,
            tenant_id=tenant_id,
            advisory_mode=SupplyAdvisoryMode.TRIAGE_STEWARD_REPROPOSAL_AUDIT,
            rate_card_id=primary_binding.rate_card_id,
            cache_disposition=FinOpsCacheDisposition.LIVE_API_CALL,
            http_status_code=last_status,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            w3c_traceparent=traceparent,
        )
        assert parsed is not None
        slices: list[ProposedArtifactSlice] = []
        raw_slices = parsed.get("proposed_slices")
        for raw_sl in (raw_slices if isinstance(raw_slices, list) else []):
            if not isinstance(raw_sl, dict):
                continue
            raw_u = raw_sl.get("unit_indices")
            u_tuple = tuple(int(u) for u in (raw_u if isinstance(raw_u, list) else []))
            density = extract_generative_slot_density_from_pages(digest.pages, unit_indices=u_tuple)
            raw_tags = raw_sl.get("market_scope_tags")
            tags = tuple(
                MarketScopeTag(str(t))
                for t in (raw_tags if isinstance(raw_tags, list) else ["GLOBAL_ALL"])
            )
            raw_auth = raw_sl.get("authority_vector")
            auth_map = raw_auth if isinstance(raw_auth, dict) else {}
            raw_ranks = raw_sl.get("cited_block_lexoranks")
            ranks = tuple(str(r) for r in (raw_ranks if isinstance(raw_ranks, list) else []))
            if not ranks:
                ranks = _collect_cited_lexoranks(digest.pages, u_tuple)
            sl_rat = _WALL1_CURRENCY_RE.sub("[REDACTED_WALL1]", str(raw_sl.get("rationale_summary", "")))
            slices.append(
                ProposedArtifactSlice(
                    target_family_code=str(raw_sl["target_family_code"]).strip().upper(),
                    variant_partition_key=str(raw_sl["variant_partition_key"]).strip() or "ROOT",
                    slice_role=SliceAuthorityRole(str(raw_sl["slice_role"])),
                    slice_topology=SliceTopology(str(raw_sl["slice_topology"])),
                    unit_indices=u_tuple,
                    family_selector_hint=str(raw_sl["family_selector_hint"])
                    if raw_sl.get("family_selector_hint") is not None
                    else None,
                    market_scope_tags=tags,
                    authority_vector=SixDomainAuthorityVector.from_dict(auth_map),
                    density_score=density,
                    cited_block_lexoranks=ranks,
                    supersedes_artifact_id=str(raw_sl["supersedes_artifact_id"])
                    if raw_sl.get("supersedes_artifact_id") is not None
                    else None,
                    rationale_summary=sl_rat[:400],
                    suggested_variant_partition_key=str(raw_sl["suggested_variant_partition_key"])
                    if raw_sl.get("suggested_variant_partition_key") is not None
                    else None,
                )
            )
        p1 = next((p for p in digest.pages if p.unit_index == 1), None)
        p1_cands: list[CoverAnchorCandidate] = []
        if p1 is not None:
            for idx_a, anc in enumerate(p1.anchors):
                p1_cands.append(
                    CoverAnchorCandidate(
                        anchor_id=anc.block_lexorank or f"p1-a{idx_a}",
                        page_number=1,
                        block_lexorank=anc.block_lexorank or f"{idx_a:04d}",
                        bbox_bps=NormalizedBBoxBps(1000, 1500 + idx_a * 400, 8500, 1850 + idx_a * 400),
                        raw_line_text=anc.markdown_preview,
                    )
                )
        cover_res = resolve_cover_title(
            page1_candidates=tuple(p1_cands),
            policy=TenantCoverNoisePolicy(brand_watermark_stop_phrases=()),
            corpus_freq=CorpusCoverFrequencySnapshot(total_distinct_family_artifacts=0, line_stats=()),
        )
        raw_rat = _WALL1_CURRENCY_RE.sub(
            "[REDACTED_WALL1]",
            str(parsed.get("triage_rationale_summary") or "").strip(),
        )
        if not raw_rat and slices:
            raw_rat = " | ".join(sl.rationale_summary for sl in slices[:2] if sl.rationale_summary).strip()
        enforced = compute_and_enforce_triage_invariants(
            artifact_id=digest.artifact_id,
            original_filename=digest.original_filename,
            total_units=digest.total_units,
            evidence_band=EvidenceBand(str(parsed["evidence_band"])),
            proposed_slices=slices,
            has_lexical_typo_correction=bool(parsed["has_lexical_typo_correction"]),
            is_multi_family_compendium_split=bool(parsed["is_multi_family_compendium_split"]),
            has_authority_conflict_with_existing=bool(parsed["has_authority_conflict_with_existing"]),
            valid_block_lexoranks=digest.valid_block_lexoranks,
            valid_existing_artifact_ids=digest.existing_artifact_ids,
            min_optical_conf_bps=digest.min_optical_conf_bps,
            basis_family_epochs=digest.basis_family_epochs,
            adapter_name=f"copilot_75pct:{deployment_seen}",
            wire_schema_sha256=WIRE_SCHEMA_SHA256,
            page1_heading=cover_res.proposed_display_title,
            cover_title_clamped_to_amber=cover_res.clamped_to_amber,
            triage_tier="TIER_B",
            model_deployment_name=deployment_seen,
            triage_rationale_summary=raw_rat[:600],
            w3c_trace_id=trace_id,
        )
        return StewardTriageReproposalResult(
            advisory_event_id=advisory_event_id,
            job_id=str(job_id),
            artifact_id=digest.artifact_id,
            triage_tier="TIER_B",
            model_slot_used=model_slot_used,
            model_deployment_name=deployment_seen,
            answer_summary=raw_rat[:600],
            triage_rationale_summary=raw_rat[:600],
            proposed_slices=enforced.proposed_slices,
            evidence_band=enforced.evidence_band,
            is_multi_family_compendium_split=enforced.is_multi_family_compendium_split,
            has_lexical_typo_correction=enforced.has_lexical_typo_correction,
            has_authority_conflict_with_existing=enforced.has_authority_conflict_with_existing,
            zero_auto_write_attested=True,
            w3c_trace_id=trace_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            rate_card_id=primary_binding.rate_card_id,
        )

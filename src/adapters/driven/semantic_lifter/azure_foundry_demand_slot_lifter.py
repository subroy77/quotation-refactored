"""Azure AI Foundry Demand Semantic Slot Lifter (`Q-DS-06`, `Q-DS-41`, `Q-DS-48`, `D-05`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 5: Azure AI Foundry `southindia` `SLOT_1`/`SLOT_3`]
- Is It a Sidecar?: NO (`0` sidecar containers; strictly bound to `DEMAND_LIVE_75PCT_POOL` `SLOT_1`/`SLOT_3`,
  `INDIA / REGIONAL_STANDARD`, `DefaultAzureCredential`, `TIER_A` Wald `Rs. 0` short-circuit, and strict 3-Set P-15 guard).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal, InvalidOperation
import json
import os
import re
from typing import Any
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import AirlockDisposition
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
)
from src.core.contexts.requirements_compliance.deontic_compliance_guards import (
    ToxicAnomalyCode,
    ToxicInputAnomalyCard,
    ToxicInputGuardPolicyProfile,
)
from src.core.ports.driven.demand_semantic_lifter_port import (
    DemandSemanticLifterPort,
    LiftedSpecGroupBatchReceipt,
    SemanticComputeTier,
)
from src.core.ports.driven.deontic_compliance_ports import (
    ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS,
    ALLOWED_POST_OCR_STATES,
    AdmittedBuyerSpanBatch,
    AsyncSemanticSlotLifterPort,
    LiftedRequirementSlotProposal,
)
from src.core.ports.driven.guild_specialist_ports import CatalogModelSlotRouterPort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_model_slot_parity import ALLOWED_INDIA_CONFIDENTIAL_SKUS
from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS,
    FourZoneAttentionFrame,
)
from src.core.shared_kernel.primitives import TenantId, TrafficLightAttention
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.spatial import parse_optional_bps_from_bps

FOUNDRY_LIFTER_API_VERSION: str = "2024-10-21"

_PRESSURE_BAR_RE: re.Pattern[str] = re.compile(
    r"(?i)(-?\d+(?:\.\d+)?)\s*(?:bar\s*\(?g\)?|barg|kg/cm2g?)"
)
_TEMP_C_RE: re.Pattern[str] = re.compile(
    r"(?i)(-?\d+(?:\.\d+)?)\s*(?:°\s*c|deg\s*c|\bc\b)"
)

LifterHttpTransport = Callable[
    [ModelSlotBindingSpec, dict[str, Any]],
    Awaitable[dict[str, Any]],
]


def _assert_demand_live_lifter_binding(
    binding: ModelSlotBindingSpec,
    *,
    expected_slot: SupplyModelSlot,
) -> None:
    if binding.plane_quota_pool is not PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL:
        raise ValueError(
            f"DEMAND_LIFTER_POOL_VIOLATION: expected DEMAND_LIVE_75PCT_POOL, got {binding.plane_quota_pool.value}"
        )
    if binding.logical_slot is not expected_slot:
        raise ValueError(
            f"DEMAND_LIFTER_SLOT_VIOLATION: expected {expected_slot.value}, got {binding.logical_slot.value}"
        )
    if binding.azure_geography not in ("INDIA", "LOCAL_ON_PREM"):
        raise ValueError(f"DEMAND_LIFTER_RESIDENCY_VIOLATION: geography={binding.azure_geography}")
    if binding.deployment_sku not in ALLOWED_INDIA_CONFIDENTIAL_SKUS:
        raise ValueError(f"DEMAND_LIFTER_SKU_VIOLATION: sku={binding.deployment_sku}")


def _assert_zone3_c11_stripped(zone_3_json: str) -> None:
    """Enforces `C-11` / Wall 1: Zone 3 stripped subclusters must contain `0` quantity/price/WORM URI keys."""
    if not zone_3_json.strip():
        return
    try:
        parsed = json.loads(zone_3_json)
    except ValueError:
        for bad_key in FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS:
            if f'"{bad_key}"' in zone_3_json:
                raise Wall1QuarantineBypassError(f"ZONE3_FORBIDDEN_KEY_DETECTED:{bad_key}")
        return

    stack: list[Any] = [parsed]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if str(k) in FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS:
                    raise Wall1QuarantineBypassError(f"ZONE3_FORBIDDEN_KEY_DETECTED:{k}")
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)


def _scan_batch_for_toxic_bounds(
    batch: AdmittedBuyerSpanBatch,
    guard_policy: ToxicInputGuardPolicyProfile,
) -> list[ToxicInputAnomalyCard]:
    anomalies: list[ToxicInputAnomalyCard] = []
    for sp in batch.spans:
        txt = sp.verbatim_quote
        for pm in _PRESSURE_BAR_RE.finditer(txt):
            try:
                p_val = Decimal(pm.group(1))
            except InvalidOperation:
                continue
            if p_val < guard_policy.min_pressure_bar_g or p_val > guard_policy.max_pressure_bar_g:
                anomalies.append(
                    ToxicInputAnomalyCard(
                        anomaly_id=f"TOX-P-{sp.span_id}",
                        line_uuid=batch.artifact_id,
                        code=ToxicAnomalyCode.TOXIC_PHYSICAL_BOUND_VIOLATION,
                        attention=TrafficLightAttention.RED,
                        observed_raw_value=pm.group(0),
                        violated_bound_or_peer_ref=(
                            f"[{guard_policy.min_pressure_bar_g}, {guard_policy.max_pressure_bar_g}] bar(g)"
                        ),
                        source_span_ids=(sp.span_id,),
                        blocks_solver=True,
                    )
                )
        for tm in _TEMP_C_RE.finditer(txt):
            try:
                t_val = Decimal(tm.group(1))
            except InvalidOperation:
                continue
            if t_val < guard_policy.min_temperature_c or t_val > guard_policy.max_temperature_c:
                anomalies.append(
                    ToxicInputAnomalyCard(
                        anomaly_id=f"TOX-T-{sp.span_id}",
                        line_uuid=batch.artifact_id,
                        code=ToxicAnomalyCode.TOXIC_PHYSICAL_BOUND_VIOLATION,
                        attention=TrafficLightAttention.RED,
                        observed_raw_value=tm.group(0),
                        violated_bound_or_peer_ref=(
                            f"[{guard_policy.min_temperature_c}, {guard_policy.max_temperature_c}] C"
                        ),
                        source_span_ids=(sp.span_id,),
                        blocks_solver=True,
                    )
                )
    return anomalies


class AzureFoundryDemandSlotLifterAdapter(DemandSemanticLifterPort, AsyncSemanticSlotLifterPort):
    """Single-mode production Demand Lifter implementing `DemandSemanticLifterPort` & `AsyncSemanticSlotLifterPort`."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        foundry_endpoint: str,
        app_env: str = "",
        dev_api_key: str | None = None,
        managed_identity_client_id: str | None = None,
        http_transport: LifterHttpTransport | None = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        if model_router is None:
            raise ValueError("LIFTER_MODEL_ROUTER_REQUIRED: bound CatalogModelSlotRouterPort is required.")
        is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
        if is_cloud and dev_api_key:
            raise RuntimeError(
                "FATAL_SECURITY_FUSE: Static Foundry API key is forbidden in cloud runtime; use DefaultAzureCredential."
            )
        self._model_router = model_router
        self._endpoint = foundry_endpoint.rstrip("/")
        self._dev_api_key = dev_api_key
        self._managed_identity_client_id = managed_identity_client_id or os.getenv("AZURE_CLIENT_ID") or None
        self._http_transport = http_transport
        self._timeout_seconds = max(1.0, float(timeout_seconds))
        self._cred: Any = None

    async def _get_bearer_token(self) -> str:
        from azure.identity.aio import DefaultAzureCredential

        if self._cred is None:
            self._cred = DefaultAzureCredential(
                managed_identity_client_id=self._managed_identity_client_id,
            )
        token = await self._cred.get_token("https://cognitiveservices.azure.com/.default")
        return str(token.token)

    async def aclose(self) -> None:
        if self._cred is not None:
            await self._cred.close()
            self._cred = None

    async def _invoke_foundry_chat(
        self,
        binding: ModelSlotBindingSpec,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if self._http_transport is not None:
            return await self._http_transport(binding, payload)

        import httpx

        url = (
            f"{self._endpoint}/openai/deployments/{binding.deployment_name}"
            f"/chat/completions?api-version={FOUNDRY_LIFTER_API_VERSION}"
        )
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._dev_api_key:
            headers["api-key"] = self._dev_api_key
        else:
            bearer = await self._get_bearer_token()
            headers["Authorization"] = f"Bearer {bearer}"

        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return dict(resp.json())

    @staticmethod
    def _parse_proposals(parsed_json: dict[str, Any]) -> tuple[LiftedRequirementSlotProposal, ...]:
        out: list[LiftedRequirementSlotProposal] = []
        for item in parsed_json.get("proposals") or ():
            if not isinstance(item, dict):
                continue
            attr_key = str(item.get("attribute_key") or "").strip()
            norm_val = str(item.get("normalized_value") or "").strip()
            if not attr_key or not norm_val:
                continue
            out.append(
                LiftedRequirementSlotProposal(
                    line_uuid=str(item.get("line_uuid") or "line-0"),
                    attribute_key=attr_key,
                    normalized_value=norm_val,
                    unit_code=str(item["unit_code"]).strip() if item.get("unit_code") is not None else None,
                    confidence_bps=parse_optional_bps_from_bps(
                        item.get("confidence_bps"),
                        default_bps=9_500,
                        field_name="proposal_confidence_bps",
                    ),
                    source_span_ids=tuple(str(s) for s in (item.get("source_span_ids") or ()) if str(s).strip()),
                )
            )
        return tuple(out)

    async def lift_ambiguous_spec_groups_async(
        self,
        *,
        tenant_id: TenantId,
        attention_frame_zones: FourZoneAttentionFrame,
        compute_tier: SemanticComputeTier,
        tranche_lease_id: UUID,
    ) -> LiftedSpecGroupBatchReceipt:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_SEMANTIC_LIFTER")

        _assert_zone3_c11_stripped(attention_frame_zones.zone_3_stripped_subclusters_json)

        # Tier-A Wald Short-Circuit Halt (`Rs. 0.00`, `0` Foundry LLM invocations!)
        if compute_tier is SemanticComputeTier.TIER_A_DETERMINISTIC_SYMBOLIC:
            return LiftedSpecGroupBatchReceipt(
                tranche_lease_id=tranche_lease_id,
                compute_tier=compute_tier,
                bp1_prefix_sha256=attention_frame_zones.epoch_pin.bp1_prefix_sha256,
                proposals=(),
                wald_short_circuit_halted=True,
                prompt_tokens_cached=0,
                prompt_tokens_uncached=0,
                completion_tokens=0,
                settled_micro_inr=0,
                deployment_name="deterministic-symbolic-tier-a",
            )

        target_slot = (
            SupplyModelSlot.SLOT_1_FAST_INTAKE_TRIAGE
            if compute_tier is SemanticComputeTier.TIER_B_FAST_MINI_FOUNDRY
            else SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY
        )
        binding = await self._model_router.resolve_verified_slot_binding(
            tenant_id.value,
            slot=target_slot,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
        )
        _assert_demand_live_lifter_binding(binding, expected_slot=target_slot)

        payload: dict[str, Any] = {
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": attention_frame_zones.zone_1_frozen_prefix},
                {
                    "role": "user",
                    "content": (
                        f"[ZONE_2_CONTEXT]\n{attention_frame_zones.zone_2_dynamic_context}\n\n"
                        f"[ZONE_3_SUBCLUSTERS]\n{attention_frame_zones.zone_3_stripped_subclusters_json}\n\n"
                        f"[ZONE_4_MEMORY]\n{attention_frame_zones.zone_4_working_memory}"
                    ),
                },
            ],
        }
        raw_resp = await self._invoke_foundry_chat(binding, payload)
        if "choices" in raw_resp and raw_resp["choices"]:
            parsed = dict(json.loads(str(raw_resp["choices"][0].get("message", {}).get("content") or "{}")))
        else:
            parsed = dict(raw_resp)

        usage = dict(raw_resp.get("usage") or {})
        prompt_details = dict(usage.get("prompt_tokens_details") or {})
        cached_toks = int(prompt_details.get("cached_tokens", attention_frame_zones.zone_1_tokens) or 0)
        total_prompt = int(usage.get("prompt_tokens", attention_frame_zones.total_tokens) or 0)
        uncached_toks = max(0, total_prompt - cached_toks)
        completion_toks = int(usage.get("completion_tokens", 0) or 0)
        settled_micro_inr = int(raw_resp.get("settled_micro_inr", max(0, (uncached_toks + completion_toks) * 2)) or 0)

        return LiftedSpecGroupBatchReceipt(
            tranche_lease_id=tranche_lease_id,
            compute_tier=compute_tier,
            bp1_prefix_sha256=attention_frame_zones.epoch_pin.bp1_prefix_sha256,
            proposals=self._parse_proposals(parsed),
            wald_short_circuit_halted=False,
            prompt_tokens_cached=max(0, cached_toks),
            prompt_tokens_uncached=uncached_toks,
            completion_tokens=max(0, completion_toks),
            settled_micro_inr=max(0, settled_micro_inr),
            deployment_name=binding.deployment_name,
        )

    async def lift_admitted_buyer_spans(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        pinned_epoch_sha256: str,
        batches: tuple[AdmittedBuyerSpanBatch, ...],
        guard_policy: ToxicInputGuardPolicyProfile,
    ) -> tuple[tuple[LiftedRequirementSlotProposal, ...], tuple[ToxicInputAnomalyCard, ...]]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_COMPLIANCE_LIFTING")

        # Strict 3-Set P-15 Buyer-Demand Allowlist validated BEFORE any Foundry invocation!
        for batch in batches:
            if (
                batch.airlock_disposition not in ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS
                or batch.post_ocr_state not in ALLOWED_POST_OCR_STATES
            ):
                raise Wall1QuarantineBypassError(
                    f"WALL1_P15_BUYER_DEMAND_BLOCKED: artifact={batch.artifact_id} "
                    f"disposition={batch.airlock_disposition.value!r} post_ocr_state={batch.post_ocr_state.value!r}"
                )
            if (
                batch.airlock_disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
                and "/chiral_redacted/" not in batch.sanitized_blob_uri
            ):
                raise Wall1QuarantineBypassError(
                    f"WALL1_P15_CHIRAL_UNREDACTED_URI_BLOCKED: artifact={batch.artifact_id}"
                )

        anomalies: list[ToxicInputAnomalyCard] = []
        for batch in batches:
            anomalies.extend(_scan_batch_for_toxic_bounds(batch, guard_policy))

        if not batches:
            return ((), tuple(anomalies))

        binding = await self._model_router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
        )
        _assert_demand_live_lifter_binding(binding, expected_slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY)

        spans_wire = [
            {
                "artifact_id": b.artifact_id,
                "spans": [
                    {
                        "span_id": sp.span_id,
                        "page": sp.page_number,
                        "quote": sp.verbatim_quote[:400],
                    }
                    for sp in b.spans
                ],
            }
            for b in batches
        ]
        payload: dict[str, Any] = {
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Extract buyer engineering requirement slot proposals as strict JSON "
                        '{"proposals":[{"line_uuid","attribute_key","normalized_value","unit_code","confidence_bps","source_span_ids"}]}. '
                        "Never invent missing safety facts or prices."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "quote_case_uuid": str(quote_case_uuid),
                            "pinned_epoch_sha256": pinned_epoch_sha256,
                            "batches": spans_wire,
                        },
                        separators=(",", ":"),
                    ),
                },
            ],
        }
        raw_resp = await self._invoke_foundry_chat(binding, payload)
        if "choices" in raw_resp and raw_resp["choices"]:
            parsed = dict(json.loads(str(raw_resp["choices"][0].get("message", {}).get("content") or "{}")))
        else:
            parsed = dict(raw_resp)

        return (self._parse_proposals(parsed), tuple(anomalies))


__all__ = [
    "AzureFoundryDemandSlotLifterAdapter",
    "FOUNDRY_LIFTER_API_VERSION",
]

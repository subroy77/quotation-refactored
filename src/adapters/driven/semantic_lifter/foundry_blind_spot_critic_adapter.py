"""Independent Cross-Architecture Clean-Room Blind-Spot Safety Critic (`Q-DS-15`, `Q-DS-48`, `LM-16`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 2: System of Intelligence x Col 5: Azure AI Foundry `southindia` `SLOT_5`]
- Is It a Sidecar?: NO (`0` sidecar containers; strictly bound to `DEMAND_LIVE_75PCT_POOL` `SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC`,
  `ModelFamily(Critic) != ModelFamily(Extractor)`, `0` `MINI`/`NANO`, `0` upstream CoT, `DefaultAzureCredential`).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal
import json
import os
import re
from typing import Any

from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
)
from src.core.ports.driven.demand_critic_and_turn_ports import (
    BlindSpotSafetyCriticPort,
    CleanRoomCriticVerdict,
    CleanRoomQuoteCriticInput,
)
from src.core.ports.driven.guild_specialist_ports import CatalogModelSlotRouterPort
from src.core.shared_kernel.demand.demand_glassbox_models import (
    BlindSpotProbeCode,
    BlindSpotRadarItem,
    BlindSpotSeverity,
)
from src.core.shared_kernel.demand.demand_model_slot_parity import ALLOWED_INDIA_CONFIDENTIAL_SKUS
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

FOUNDRY_CRITIC_API_VERSION: str = "2024-10-21"

_MISSING_SPEC_REF_RE: re.Pattern[str] = re.compile(
    r"(?i)\b(?:refer\s+attached|see\s+annexure|as\s+per\s+spec|missing\s+datasheet|not\s+attached)\b"
)
_SITE_EMAIL_CUE_RE: re.Pattern[str] = re.compile(
    r"(?i)\b(?:site\s+visit|as\s+per\s+email|trailing\s+mail|discussed\s+over|verbal|override)\b"
)

CriticHttpTransport = Callable[
    [ModelSlotBindingSpec, dict[str, Any]],
    Awaitable[dict[str, Any]],
]


def _assert_orthogonal_demand_critic_binding(
    binding: ModelSlotBindingSpec,
    *,
    extractor_model_family_lineage: str,
) -> None:
    """Enforces `LM-16` / `Q-DS-48`: `DEMAND_LIVE_75PCT_POOL`, `SLOT_5`, India residency, cross-architecture lineage."""
    if binding.plane_quota_pool is not PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL:
        raise ValueError(
            f"DEMAND_CRITIC_POOL_VIOLATION: expected DEMAND_LIVE_75PCT_POOL, got {binding.plane_quota_pool.value}"
        )
    if binding.logical_slot is not SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC:
        raise ValueError(
            f"DEMAND_CRITIC_SLOT_VIOLATION: expected SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC, got {binding.logical_slot.value}"
        )
    if binding.azure_geography not in ("INDIA", "LOCAL_ON_PREM"):
        raise ValueError(f"DEMAND_CRITIC_RESIDENCY_VIOLATION: geography={binding.azure_geography}")
    if binding.deployment_sku not in ALLOWED_INDIA_CONFIDENTIAL_SKUS:
        raise ValueError(f"DEMAND_CRITIC_SKU_VIOLATION: sku={binding.deployment_sku}")

    critic_lineage = binding.model_family_lineage.strip().upper()
    extractor_lineage = extractor_model_family_lineage.strip().upper()
    if not critic_lineage:
        raise ValueError("DEMAND_CRITIC_EMPTY_LINEAGE")
    if "MINI" in critic_lineage or "NANO" in critic_lineage:
        raise ValueError(f"DEMAND_CRITIC_FORBIDS_MINI_OR_NANO: {binding.model_family_lineage}")
    if critic_lineage == extractor_lineage:
        raise ValueError(
            f"CRITIC_MUST_BE_CROSS_ARCHITECTURE_LINEAGE: critic={binding.model_family_lineage!r} "
            f"matches extractor={extractor_model_family_lineage!r}"
        )


def _run_deterministic_six_blind_spot_probes(
    critic_input: CleanRoomQuoteCriticInput,
) -> list[BlindSpotRadarItem]:
    """Evaluates all `6` `BlindSpotProbeCode`s deterministically over type-stripped `CleanRoomQuoteCriticInput`."""
    radar: list[BlindSpotRadarItem] = []
    all_group_ids = tuple(g.spec_group_id for g in critic_input.candidate_groups)

    # Probe 1: UNCONSUMED_SPAN
    if critic_input.unmapped_buyer_note_snippets:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.UNCONSUMED_SPAN,
                severity=BlindSpotSeverity.MEDIUM,
                headline="Unmapped buyer technical notes require review",
                detail=f"Unconsumed buyer snippets ({len(critic_input.unmapped_buyer_note_snippets)}): "
                + "; ".join(s[:120] for s in critic_input.unmapped_buyer_note_snippets[:4]),
                citations=(),
                affected_spec_group_ids=all_group_ids,
                blocks_frozen_issuance=False,
            )
        )

    # Probe 2: RASTER_CAP_OVERFLOW
    if critic_input.unscanned_or_low_conf_page_refs:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.RASTER_CAP_OVERFLOW,
                severity=BlindSpotSeverity.HIGH,
                headline="Unscanned or low-confidence buyer pages remain unverified",
                detail="Pages requiring optical verification or raster overflow grant: "
                + ", ".join(critic_input.unscanned_or_low_conf_page_refs[:8]),
                citations=(),
                affected_spec_group_ids=all_group_ids,
                blocks_frozen_issuance=True,
            )
        )

    # Probe 3: MISSING_REFERENCED_SPEC
    uncited_groups = tuple(g.spec_group_id for g in critic_input.candidate_groups if not g.evidence_citations)
    missing_ref_notes = [
        sn for sn in critic_input.unmapped_buyer_note_snippets if _MISSING_SPEC_REF_RE.search(sn)
    ]
    if uncited_groups or missing_ref_notes:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.MISSING_REFERENCED_SPEC,
                severity=BlindSpotSeverity.HIGH,
                headline="Referenced specification or evidence citation missing",
                detail=(
                    f"Uncited groups={list(uncited_groups)}; referenced missing notes={len(missing_ref_notes)}"
                ),
                citations=(),
                affected_spec_group_ids=uncited_groups or all_group_ids,
                blocks_frozen_issuance=bool(uncited_groups),
            )
        )

    # Probe 4: SITE_EMAIL_COUPLING
    site_cues = [sn for sn in critic_input.unmapped_buyer_note_snippets if _SITE_EMAIL_CUE_RE.search(sn)]
    if site_cues:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.SITE_EMAIL_COUPLING,
                severity=BlindSpotSeverity.MEDIUM,
                headline="Site/email revision coupling cues detected in buyer notes",
                detail="; ".join(s[:120] for s in site_cues[:4]),
                citations=(),
                affected_spec_group_ids=all_group_ids,
                blocks_frozen_issuance=False,
            )
        )

    # Probe 5: NEAR_MARGIN_ASSUMPTION
    failed_proof_groups: list[str] = []
    near_margin_groups: list[str] = []
    for grp in critic_input.candidate_groups:
        for prf in grp.physics_proofs:
            if not prf.satisfied:
                if grp.spec_group_id not in failed_proof_groups:
                    failed_proof_groups.append(grp.spec_group_id)
            elif prf.rhs_value != Decimal("0"):
                ratio_delta = abs(prf.rhs_value - prf.lhs_value) / abs(prf.rhs_value)
                if ratio_delta <= Decimal("0.05") and grp.spec_group_id not in near_margin_groups:
                    near_margin_groups.append(grp.spec_group_id)
    if failed_proof_groups:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.NEAR_MARGIN_ASSUMPTION,
                severity=BlindSpotSeverity.HIGH,
                headline="Unsatisfied deterministic physics inequality witness detected",
                detail=f"Groups failing physics boundary check: {', '.join(failed_proof_groups)}",
                citations=(),
                affected_spec_group_ids=tuple(failed_proof_groups),
                blocks_frozen_issuance=True,
            )
        )
    elif near_margin_groups:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.NEAR_MARGIN_ASSUMPTION,
                severity=BlindSpotSeverity.MEDIUM,
                headline="Operating margin within 5% of physical rating limit",
                detail=f"Near-margin groups requiring engineer check: {', '.join(near_margin_groups)}",
                citations=(),
                affected_spec_group_ids=tuple(near_margin_groups),
                blocks_frozen_issuance=False,
            )
        )

    # Probe 6: COMMERCIAL_GTC_HANDOFF
    if critic_input.gtc_commercial_tray_summaries:
        radar.append(
            BlindSpotRadarItem(
                probe_code=BlindSpotProbeCode.COMMERCIAL_GTC_HANDOFF,
                severity=BlindSpotSeverity.INFO,
                headline="Commercial GTC clauses routed to commercial handoff tray (Wall 1)",
                detail="; ".join(s[:120] for s in critic_input.gtc_commercial_tray_summaries[:6]),
                citations=(),
                affected_spec_group_ids=all_group_ids,
                blocks_frozen_issuance=False,
            )
        )

    return radar


class FoundryBlindSpotCriticAdapter(BlindSpotSafetyCriticPort):
    """Single-mode production `BlindSpotSafetyCriticPort` bound strictly to `foundryDemandLive` `SLOT_5`."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        foundry_endpoint: str,
        app_env: str = "",
        dev_api_key: str | None = None,
        managed_identity_client_id: str | None = None,
        http_transport: CriticHttpTransport | None = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        if model_router is None:
            raise ValueError("CRITIC_MODEL_ROUTER_REQUIRED: bound CatalogModelSlotRouterPort is required.")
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

    async def _invoke_foundry_critic(
        self,
        binding: ModelSlotBindingSpec,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if self._http_transport is not None:
            return await self._http_transport(binding, payload)

        import httpx

        url = (
            f"{self._endpoint}/openai/deployments/{binding.deployment_name}"
            f"/chat/completions?api-version={FOUNDRY_CRITIC_API_VERSION}"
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

    async def evaluate_clean_room_blind_spots_async(
        self,
        critic_input: CleanRoomQuoteCriticInput,
    ) -> CleanRoomCriticVerdict:
        if critic_input.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CRITIC")

        binding = await self._model_router.resolve_verified_slot_binding(
            critic_input.tenant_id,
            slot=SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
        )
        _assert_orthogonal_demand_critic_binding(
            binding,
            extractor_model_family_lineage=critic_input.extractor_model_family_lineage,
        )

        # Deterministic baseline across all 6 BlindSpotProbeCodes on type-stripped CleanRoomQuoteCriticInput
        radar_items = _run_deterministic_six_blind_spot_probes(critic_input)

        # Strictly type-stripped clean-room payload (0 upstream CoT or rationale prose!)
        clean_room_wire = {
            "quote_case_uuid": str(critic_input.quote_case_uuid),
            "revision_label": critic_input.revision_label,
            "pinned_epoch_sha256": critic_input.pinned_epoch_sha256,
            "admitted_artifact_labels": list(critic_input.admitted_artifact_labels),
            "unscanned_or_low_conf_page_refs": list(critic_input.unscanned_or_low_conf_page_refs),
            "unmapped_buyer_note_snippets": list(critic_input.unmapped_buyer_note_snippets),
            "gtc_commercial_tray_summaries": list(critic_input.gtc_commercial_tray_summaries),
            "candidate_groups": [
                {
                    "spec_group_id": g.spec_group_id,
                    "family_code": g.family_code,
                    "selected_model_code": g.selected_model_code,
                    "tag_count": len(g.tag_numbers),
                    "resolved_slot_pairs": [list(p) for p in g.resolved_slot_pairs],
                    "governing_lead_time_tier": g.governing_lead_time_tier,
                    "country_of_origin_iso2": g.country_of_origin_iso2,
                    "physics_satisfied": all(p.satisfied for p in g.physics_proofs),
                    "citation_count": len(g.evidence_citations),
                }
                for g in critic_input.candidate_groups
            ],
        }
        payload: dict[str, Any] = {
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an independent clean-room engineering safety critic. Audit the stripped quotation "
                        "bundle across all 6 blind-spot probes (UNCONSUMED_SPAN, RASTER_CAP_OVERFLOW, "
                        "MISSING_REFERENCED_SPEC, SITE_EMAIL_COUPLING, NEAR_MARGIN_ASSUMPTION, COMMERCIAL_GTC_HANDOFF). "
                        'Return strict JSON {"radar_items":[...],"delivery_term_note":"...","inspection_note":"..."}. '
                        "Never quote prices."
                    ),
                },
                {"role": "user", "content": json.dumps(clean_room_wire, separators=(",", ":"))},
            ],
        }

        raw_resp = await self._invoke_foundry_critic(binding, payload)
        if "choices" in raw_resp and raw_resp["choices"]:
            parsed = dict(json.loads(str(raw_resp["choices"][0].get("message", {}).get("content") or "{}")))
        else:
            parsed = dict(raw_resp)

        valid_probe_vals = {p.value for p in BlindSpotProbeCode}
        valid_sev_vals = {s.value for s in BlindSpotSeverity}
        for extra in parsed.get("radar_items") or ():
            if not isinstance(extra, dict):
                continue
            p_raw = str(extra.get("probe_code") or "").upper()
            if p_raw not in valid_probe_vals:
                continue
            s_raw = str(extra.get("severity") or BlindSpotSeverity.MEDIUM.value).upper()
            sev_enum = BlindSpotSeverity(s_raw) if s_raw in valid_sev_vals else BlindSpotSeverity.MEDIUM
            radar_items.append(
                BlindSpotRadarItem(
                    probe_code=BlindSpotProbeCode(p_raw),
                    severity=sev_enum,
                    headline=str(extra.get("headline") or p_raw)[:180],
                    detail=str(extra.get("detail") or "")[:400],
                    citations=(),
                    affected_spec_group_ids=tuple(
                        str(gid) for gid in (extra.get("affected_spec_group_ids") or ()) if str(gid).strip()
                    ),
                    blocks_frozen_issuance=bool(extra.get("blocks_frozen_issuance", False)),
                )
            )

        requires_red_hold = any(item.blocks_frozen_issuance for item in radar_items)
        delivery_note = str(parsed.get("delivery_term_note") or "Standard ex-works technical baseline").strip()
        inspection_note = str(parsed.get("inspection_note") or "Standard factory routine test").strip()

        return CleanRoomCriticVerdict(
            critic_model_family_lineage=binding.model_family_lineage,
            critic_deployment_name=binding.deployment_name,
            probes_executed=tuple(BlindSpotProbeCode),
            radar_items=tuple(radar_items),
            requires_engineer_red_hold=requires_red_hold,
            delivery_term_note=delivery_note,
            inspection_note=inspection_note,
            commercial_handoff_flags=critic_input.gtc_commercial_tray_summaries,
        )


__all__ = [
    "FOUNDRY_CRITIC_API_VERSION",
    "FoundryBlindSpotCriticAdapter",
]

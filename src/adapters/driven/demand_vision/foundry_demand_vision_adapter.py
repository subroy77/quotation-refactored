"""Demand-Side Frontier Vision Adapter & Read-Only Hardware/CAD Worker (`Q-DS-46`, `Q-DS-48`, `LM-16`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 5: Azure AI Foundry `southindia` `SLOT_2`]
- Is It a Sidecar?: NO (`0` sidecar containers; strictly bound to `DEMAND_LIVE_75PCT_POOL` `SLOT_2_FRONTIER_VISION_PRIMARY`
  with `INDIA / REGIONAL_STANDARD` residency, `0` `MINI`/`NANO` downgrade, `detail="high"`, and `DefaultAzureCredential`).
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
import hashlib
import json
import logging
import os
from typing import Any
from uuid import UUID

from src.adapters.driven.catalog_guild.pillow_som_cropper import (
    PillowSomAndBlindApertureCropper,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PacketArtifactClassification,
    PostOcrVerificationState,
)
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
)
from src.core.ports.driven.demand_vision_ports import DemandVisionInspectionPort
from src.core.ports.driven.guild_specialist_ports import CatalogModelSlotRouterPort
from src.core.ports.driven.intake_extraction_ports import (
    ExtractedArtifactFragment,
    VisionCadExtractionWorkerPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_model_slot_parity import ALLOWED_INDIA_CONFIDENTIAL_SKUS
from src.core.shared_kernel.pdf_visual_signals import (
    ColorDiffRole,
    ColorDiffToken,
    DemandVisionInspectionRequest,
    DemandVisionInspectionResult,
    SelectionMarkObservation,
    SelectionMarkState,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.spatial import (
    NormalizedBBoxBps,
    parse_optional_bps_from_bps,
)

_LOGGER = logging.getLogger(__name__)

DEMAND_VISION_RATE_CARD_ID: str = "azure-openai:gpt-4.1:2025-04-14:v1"
VISION_CONFIDENCE_AMBER_FLOOR_BPS: int = 9_500
FOUNDRY_VISION_API_VERSION: str = "2024-10-21"
DEFAULT_SANITIZED_CONTAINER: str = "demand-rfq-sanitized"

# Strict 2-Set Vision Plane P-15 Allowlist (`D-08` / `Q-DS-46`)
VISION_ALLOWED_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
    }
)
VISION_ALLOWED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)

VisionHttpTransport = Callable[
    [ModelSlotBindingSpec, dict[str, Any]],
    Awaitable[dict[str, Any]],
]


def _split_sanitized_uri(uri: str, *, default_container: str) -> tuple[str, str]:
    cleaned = uri.strip()
    for scheme in ("azure-blob://", "blob://", "claim-check://"):
        if cleaned.startswith(scheme):
            cleaned = cleaned[len(scheme) :]
            break
    cleaned = cleaned.lstrip("/")
    if "/" in cleaned:
        container, blob_name = cleaned.split("/", 1)
        return (container, blob_name)
    return (default_container, cleaned)


def _assert_frontier_demand_vision_binding(binding: ModelSlotBindingSpec) -> None:
    """Enforces `LM-16` / `Q-DS-48`: `DEMAND_LIVE_75PCT_POOL`, `SLOT_2`, India residency, zero `MINI`/`NANO`."""
    if binding.plane_quota_pool is not PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL:
        raise ValueError(
            f"DEMAND_VISION_POOL_VIOLATION: expected DEMAND_LIVE_75PCT_POOL, got {binding.plane_quota_pool.value}"
        )
    if binding.logical_slot is not SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY:
        raise ValueError(
            f"DEMAND_VISION_SLOT_VIOLATION: expected SLOT_2_FRONTIER_VISION_PRIMARY, got {binding.logical_slot.value}"
        )
    if binding.azure_geography not in ("INDIA", "LOCAL_ON_PREM"):
        raise ValueError(f"DEMAND_VISION_RESIDENCY_VIOLATION: geography={binding.azure_geography}")
    if binding.deployment_sku not in ALLOWED_INDIA_CONFIDENTIAL_SKUS:
        raise ValueError(f"DEMAND_VISION_SKU_VIOLATION: sku={binding.deployment_sku}")
    upper_lineage = binding.model_family_lineage.upper()
    if "MINI" in upper_lineage or "NANO" in upper_lineage:
        raise ValueError(
            f"DEMAND_VISION_FORBIDS_MINI_OR_NANO: frontier vision required, got {binding.model_family_lineage}"
        )


class FoundryDemandVisionAdapter(DemandVisionInspectionPort):
    """Single-mode production `DemandVisionInspectionPort` bound strictly to `foundryDemandLive` `SLOT_2`."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        foundry_endpoint: str,
        app_env: str = "",
        dev_api_key: str | None = None,
        managed_identity_client_id: str | None = None,
        http_transport: VisionHttpTransport | None = None,
        cropper: PillowSomAndBlindApertureCropper | None = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        if model_router is None:
            raise ValueError("VISION_MODEL_ROUTER_REQUIRED: bound CatalogModelSlotRouterPort is required.")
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
        self._cropper = cropper or PillowSomAndBlindApertureCropper()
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

    async def _invoke_foundry_vision(
        self,
        binding: ModelSlotBindingSpec,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if self._http_transport is not None:
            return await self._http_transport(binding, payload)

        import httpx

        url = (
            f"{self._endpoint}/openai/deployments/{binding.deployment_name}"
            f"/chat/completions?api-version={FOUNDRY_VISION_API_VERSION}"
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

    async def inspect_visual_artifact(
        self,
        request: DemandVisionInspectionRequest,
    ) -> DemandVisionInspectionResult:
        if request.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DEMAND_VISION")
        if not request.image_png_bytes:
            raise ValueError("VISION_IMAGE_PNG_BYTES_EMPTY")

        binding = await self._model_router.resolve_verified_slot_binding(
            request.tenant_id,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.DEMAND_LIVE_75PCT_POOL,
            sensitivity=PayloadSensitivityClass.CONFIDENTIAL_CLIENT_ENQUIRY_OR_PO,
        )
        _assert_frontier_demand_vision_binding(binding)

        effective_png = request.image_png_bytes
        if request.crop_region_bps is not None:
            clean_crop, _som_crop = await asyncio.to_thread(
                self._cropper.render_padded_som_crop,
                request.image_png_bytes,
                region_bbox_bps=request.crop_region_bps,
            )
            effective_png = clean_crop

        b64_img = base64.b64encode(effective_png).decode("ascii")
        system_prompt = (
            "You are a precision engineering visual inspector. Return strict JSON with keys: "
            "visible_text_tokens (list[str]), selection_mark_overrides (list[{mark_id,state,confidence_bps,bbox_bps}]), "
            "color_highlighted_deltas (list[{text_token,highlight_color_label,diff_role,bbox_bps,confidence_bps}]), "
            "nameplate_serial_or_model_codes (list[str]), hardware_mounting_cues (list[str]), overall_confidence_bps (int 0..10000). "
            "Never invent dimensions or prices."
        )
        request_payload: dict[str, Any] = {
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                f"inspection_kind={request.inspection_kind}; "
                                f"artifact_id={request.artifact_id}; unit_index={request.unit_index}"
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64_img}",
                                "detail": "high",
                            },
                        },
                    ],
                },
            ],
        }

        raw_resp = await self._invoke_foundry_vision(binding, request_payload)
        parsed: dict[str, Any]
        if "choices" in raw_resp and raw_resp["choices"]:
            msg_content = str(raw_resp["choices"][0].get("message", {}).get("content") or "{}")
            parsed = dict(json.loads(msg_content))
        else:
            parsed = dict(raw_resp)

        overall_conf_bps = parse_optional_bps_from_bps(
            parsed.get("overall_confidence_bps"),
            default_bps=9_000,
            field_name="overall_confidence_bps",
        )

        sel_overrides: list[SelectionMarkObservation] = []
        for idx, sm in enumerate(parsed.get("selection_mark_overrides") or ()):
            if not isinstance(sm, dict):
                continue
            b_raw = sm.get("bbox_bps") or {}
            bbox = NormalizedBBoxBps(
                x0_bps=int(b_raw.get("x0_bps", 0)),
                y0_bps=int(b_raw.get("y0_bps", 0)),
                x1_bps=int(b_raw.get("x1_bps", 10_000)),
                y1_bps=int(b_raw.get("y1_bps", 10_000)),
            )
            sm_conf = parse_optional_bps_from_bps(
                sm.get("confidence_bps"),
                default_bps=overall_conf_bps,
                field_name="selection_mark_confidence_bps",
            )
            raw_state = str(sm.get("state") or SelectionMarkState.AMBIGUOUS_PUA_CROP.value).upper()
            state_enum = (
                SelectionMarkState(raw_state)
                if raw_state in {m.value for m in SelectionMarkState}
                else SelectionMarkState.AMBIGUOUS_PUA_CROP
            )
            sel_overrides.append(
                SelectionMarkObservation(
                    mark_id=str(sm.get("mark_id") or f"vmark-{idx:04d}"),
                    state=state_enum,
                    confidence_bps=sm_conf,
                    bbox_bps=bbox,
                    overlaps_pua_codepoints=tuple(int(c) for c in (sm.get("overlaps_pua_codepoints") or ())),
                    verified_by_vision=True,
                    requires_engineer_amber_confirm=(sm_conf < VISION_CONFIDENCE_AMBER_FLOOR_BPS),
                )
            )

        color_deltas: list[ColorDiffToken] = []
        for cd in parsed.get("color_highlighted_deltas") or ():
            if not isinstance(cd, dict):
                continue
            b_raw = cd.get("bbox_bps") or {}
            bbox = NormalizedBBoxBps(
                x0_bps=int(b_raw.get("x0_bps", 0)),
                y0_bps=int(b_raw.get("y0_bps", 0)),
                x1_bps=int(b_raw.get("x1_bps", 10_000)),
                y1_bps=int(b_raw.get("y1_bps", 10_000)),
            )
            raw_role = str(cd.get("diff_role") or ColorDiffRole.OTHER_COLOR_CALLOUT.value).upper()
            role_enum = (
                ColorDiffRole(raw_role)
                if raw_role in {m.value for m in ColorDiffRole}
                else ColorDiffRole.OTHER_COLOR_CALLOUT
            )
            color_deltas.append(
                ColorDiffToken(
                    text_token=str(cd.get("text_token") or "").strip(),
                    highlight_color_label=str(cd.get("highlight_color_label") or "UNKNOWN").strip(),
                    diff_role=role_enum,
                    bbox_bps=bbox,
                    confidence_bps=parse_optional_bps_from_bps(
                        cd.get("confidence_bps"),
                        default_bps=overall_conf_bps,
                        field_name="color_diff_confidence_bps",
                    ),
                )
            )

        needs_amber = overall_conf_bps < VISION_CONFIDENCE_AMBER_FLOOR_BPS or any(
            sm.requires_engineer_amber_confirm for sm in sel_overrides
        )

        return DemandVisionInspectionResult(
            provider_fingerprint=f"foundry-demand-live:{binding.deployment_name}:{binding.pinned_model_version}",
            rate_card_id=binding.rate_card_id or DEMAND_VISION_RATE_CARD_ID,
            visible_text_tokens=tuple(str(t) for t in (parsed.get("visible_text_tokens") or ()) if str(t).strip()),
            selection_mark_overrides=tuple(sel_overrides),
            color_highlighted_deltas=tuple(color_deltas),
            nameplate_serial_or_model_codes=tuple(
                str(c) for c in (parsed.get("nameplate_serial_or_model_codes") or ()) if str(c).strip()
            ),
            hardware_mounting_cues=tuple(
                str(h) for h in (parsed.get("hardware_mounting_cues") or ()) if str(h).strip()
            ),
            overall_confidence_bps=overall_conf_bps,
            requires_engineer_amber_confirm=needs_amber,
        )


class HardwarePhotoAndCadVisionWorker(VisionCadExtractionWorkerPort):
    """Read-only Vision/CAD worker (`0` DB commit handles) enforcing strict 2-Set P-15 Vision allowlist."""

    def __init__(
        self,
        *,
        blob_vault: CatalogBlobVaultPort,
        vision_port: DemandVisionInspectionPort,
        default_container: str = DEFAULT_SANITIZED_CONTAINER,
    ) -> None:
        if blob_vault is None:
            raise ValueError("VISION_WORKER_BLOB_VAULT_REQUIRED: bound CatalogBlobVaultPort is required.")
        if vision_port is None:
            raise ValueError("VISION_WORKER_PORT_REQUIRED: bound DemandVisionInspectionPort is required.")
        self._blob_vault = blob_vault
        self._vision_port = vision_port
        self._default_container = default_container

    async def extract_vision_and_cad_fragments(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifacts: tuple[PacketArtifactClassification, ...],
    ) -> tuple[ExtractedArtifactFragment, ...]:
        del quote_case_uuid
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_VISION_WORKER")

        # Strict 2-Set P-15 Vision Allowlist validated fail-closed BEFORE any blob I/O or VLM call!
        for art in artifacts:
            if (
                art.disposition not in VISION_ALLOWED_DISPOSITIONS
                or art.post_ocr_state not in VISION_ALLOWED_POST_OCR_STATES
            ):
                raise Wall1QuarantineBypassError(
                    f"WALL1_P15_VISION_BLOCKED: artifact={art.artifact_id} disposition={art.disposition.value!r} "
                    f"post_ocr_state={art.post_ocr_state.value!r} not in 2-set Vision allowlist."
                )

        fragments: list[ExtractedArtifactFragment] = []
        for art_idx, art in enumerate(artifacts, start=1):
            c_name, b_name = _split_sanitized_uri(
                art.claim_check_blob_uri,
                default_container=self._default_container,
            )
            img_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=c_name,
                blob_name=b_name,
                tenant_id=tenant_id,
            )
            res = await self._vision_port.inspect_visual_artifact(
                DemandVisionInspectionRequest(
                    tenant_id=tenant_id,
                    artifact_id=art.artifact_id,
                    unit_index=1,
                    image_png_bytes=img_bytes,
                    inspection_kind="BUYER_VISUAL_DIFF_OR_PHOTO",
                )
            )
            lines_to_emit = [
                *res.visible_text_tokens,
                *(f"NAMEPLATE:{code}" for code in res.nameplate_serial_or_model_codes),
                *(f"MOUNTING:{cue}" for cue in res.hardware_mounting_cues),
                *(f"DIFF[{d.diff_role.value}]:{d.text_token}" for d in res.color_highlighted_deltas),
            ]
            for seq, text_val in enumerate(lines_to_emit, start=1):
                frag_id = hashlib.sha256(
                    f"vision:{art.doc_sha256}:{art_idx}:{seq}:{text_val}".encode("utf-8")
                ).hexdigest()[:16]
                fragments.append(
                    ExtractedArtifactFragment(
                        fragment_id=f"vis-{frag_id}",
                        source_doc_sha256=art.doc_sha256,
                        relative_path=art.original_filename,
                        page_num=1,
                        lexo_rank=f"{art_idx:04d}.{seq:05d}",
                        modality_kind="HARDWARE_PHOTO_OR_CAD",
                        verbatim_text=text_val[:400],
                        bbox=NormalizedBBoxBps(x0_bps=0, y0_bps=0, x1_bps=10_000, y1_bps=10_000),
                        optical_conf_bps=res.overall_confidence_bps,
                    )
                )
        return tuple(fragments)


__all__ = [
    "DEMAND_VISION_RATE_CARD_ID",
    "FOUNDRY_VISION_API_VERSION",
    "FoundryDemandVisionAdapter",
    "HardwarePhotoAndCadVisionWorker",
    "VISION_ALLOWED_DISPOSITIONS",
    "VISION_ALLOWED_POST_OCR_STATES",
    "VISION_CONFIDENCE_AMBER_FLOOR_BPS",
]

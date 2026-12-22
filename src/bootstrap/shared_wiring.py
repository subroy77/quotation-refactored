"""Building blocks shared by the web container, the workers and the batch jobs.

Adapters and helpers that more than one process builds the same way: bearer tokens, the blob
vault, the embedding stack, model-backed runtime adapters, cartridge discovery and signing seeds.

Moved out of `src/bootstrap/container.py`, which still re-exports every name defined here.
"""

from __future__ import annotations

from collections.abc import Awaitable
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID
import asyncio
import json
import os
import re

from src.adapters.driven.proposal_renderer.stationery_preview_adapter import StationPreviewRenderArtifact
from src.adapters.driven.proposal_renderer.stationery_preview_adapter import get_starter_template_slot_bytes
from src.adapters.driven.proposal_renderer.stationery_preview_adapter import probe_pdf_renderer_status
from src.adapters.driven.proposal_renderer.stationery_preview_adapter import rasterize_preview_pdf_page_png
from src.adapters.driven.proposal_renderer.stationery_preview_adapter import render_stationery_preview_bundle
from src.core.ports.driven.bundle_and_retrieval_ports import EmbeddingBatchProviderPort
from src.core.ports.driven.cohort_discovery_ports import CohortBarrierRepositoryPort
from src.core.ports.driven.corpus_triage_ports import CatalogCorpusTriagePort
from src.core.ports.driven.corpus_triage_ports import CorpusTriageRepositoryPort
from src.core.ports.driven.demand_critic_and_turn_ports import BlindSpotSafetyCriticPort
from src.core.ports.driven.demand_semantic_lifter_port import DemandSemanticLifterPort
from src.core.ports.driven.demand_vision_ports import DemandVisionInspectionPort
from src.core.ports.driven.guild_specialist_ports import CatalogModelSlotRouterPort
from src.core.ports.driven.normative_pack_authoring_ports import TenantNormativePackReleaseRepositoryPort
from src.core.ports.driven.optical_extraction_ports import CatalogCoordinateExtractorPort
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort


REPO_ROOT = Path(__file__).resolve().parents[2]

_GIT_SHA40_RE = re.compile(r"\A[0-9a-f]{40}\Z", re.ASCII)


def _resolve_kernel_git_sha() -> str:
    raw = os.getenv("BUILD_GIT_SHA", "").strip().lower()
    if _GIT_SHA40_RE.match(raw):
        return raw
    return "0" * 40


def _make_pg_tenant_pack_pin_resolver(
    pg_pool: Any,
    owner_loop: asyncio.AbstractEventLoop | None,
    pack_loader_holder: list[Any],
    *,
    worm_notary: Any | None = None,
    release_repo: TenantNormativePackReleaseRepositoryPort | None = None,
) -> Callable[[UUID], tuple[Any, ...]]:
    """Builds an unbounded thread-safe `StratumBetaPackPin` resolver (`0` `LIMIT 100` eviction, `FR-06`/`FR-07`)."""
    from src.adapters.driven.normative_packs.pg_layered_normative_pack_adapter import (
        make_unbounded_pg_tenant_pack_pin_resolver,
    )

    return make_unbounded_pg_tenant_pack_pin_resolver(
        pg_pool,
        owner_loop,
        pack_loader_holder,
        worm_notary=worm_notary,
        release_repo=release_repo,
    )


async def _load_dev55_only_ground_truth_port_async(
    blob_vault: CatalogBlobVaultPort | None,
    *,
    is_cloud: bool,
) -> Any:
    """Loads `DEV_55`-only ground-truth parser for `workbenchGateway` (`allow_holdout_sas=False`, Wall-5 intact)."""
    from src.adapters.driven.ground_truth_parser.reference_offer_docx_parser import (
        AirlockedGroundTruthDocxAstAdapter,
    )

    eff_dir = _discover_registered_cartridge_dir()
    if eff_dir is None:
        return None
    if not is_cloud:
        try:
            return AirlockedGroundTruthDocxAstAdapter(
                cartridge_dir=eff_dir,
                evaluation_mode="DEV_ITERATION",
            )
        except Exception:
            return None
    if blob_vault is None:
        return None
    try:
        raw_bytes = await blob_vault.get_claim_check_bytes(
            container_name="eval-dev55-vault",
            blob_name="ground_truth_dev55_ast.json",
        )
        dev_doc = dict(json.loads(raw_bytes.decode("utf-8")))
        return AirlockedGroundTruthDocxAstAdapter(
            cartridge_dir=eff_dir,
            evaluation_mode="DEV_ITERATION",
            raw_gt_override=dev_doc,
        )
    except Exception:
        return None


def _build_azure_bearer_token_provider(
    azure_cred: Any,
    *,
    scope: str = "https://cognitiveservices.azure.com/.default",
) -> Callable[[], Awaitable[str]]:
    async def _get_token() -> str:
        tok = await azure_cred.get_token(scope)
        return str(tok.token)

    return _get_token


def _discover_registered_cartridge_dir() -> Path | None:
    carts_root = REPO_ROOT / "cartridges"
    if not carts_root.is_dir():
        return None
    slug = os.getenv("CARTRIDGE_SLUG", "").strip().lower()
    if slug:
        candidate = carts_root / slug
        if (candidate / "merkle_seal.json").is_file():
            return candidate
    registered = sorted(
        p for p in carts_root.iterdir() if p.is_dir() and (p / "merkle_seal.json").is_file()
    )
    if len(registered) == 1:
        return registered[0]
    return None


def _resolve_stationery_preview_callables(
    cartridge_registry_port: Any | None = None,
) -> tuple[
    Callable[[], tuple[bool, str]],
    Callable[[Any], bytes],
    Callable[..., Any],
    Callable[..., Any],
]:
    from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
        TenantCartridgeRegistryAdapter,
    )

    c_dir: Path | None
    if isinstance(cartridge_registry_port, TenantCartridgeRegistryAdapter):
        c_dir = cartridge_registry_port._cartridge_dir
    else:
        c_dir = _discover_registered_cartridge_dir()

    if c_dir is None:
        return (
            probe_pdf_renderer_status,
            get_starter_template_slot_bytes,
            render_stationery_preview_bundle,
            rasterize_preview_pdf_page_png,
        )

    import hashlib
    from src.adapters.driven.proposal_renderer.canonical_template_pack_builder import (
        build_multipage_sample_offer_and_isa20_fixture,
        get_builtin_canonical_slot_bytes,
    )
    from src.adapters.driven.proposal_renderer.technical_proposal_exporter import (
        TechnicalProposalDocumentExporter,
    )
    from src.adapters.driven.proposal_renderer.weasyprint_pdf_renderer import (
        MAX_PDF_PAGES,
        WeasyPrintPageLimitExceededError,
        WeasyPrintRenderTimeoutError,
        WeasyPrintSsrfBlockedError,
    )

    def _bound_get_starter_bytes(slot_role: Any) -> bytes:
        return get_builtin_canonical_slot_bytes(slot_role, cartridge_dir=c_dir)

    async def _bound_render_preview_bundle(
        *,
        tag_count: int,
        custom_html_str: str | None,
        custom_docx_bytes: bytes | None,
        max_pdf_pages: int | None,
        preview_semaphore: asyncio.Semaphore,
        blob_vault: Any = None,
        tenant_id: UUID | None = None,
        preview_container: str = "supply-stationery-previews",
    ) -> StationPreviewRenderArtifact:
        def _prepare_fixture_and_exporter() -> tuple[Any, Any, str, Any]:
            snap, st, ref = build_multipage_sample_offer_and_isa20_fixture(
                tag_count=tag_count,
                cartridge_dir=c_dir,
            )
            return snap, st, ref, TechnicalProposalDocumentExporter(cartridge_dir=c_dir)

        snapshot, state, ref_no, exporter = await asyncio.to_thread(_prepare_fixture_and_exporter)
        clamped_pages = (
            max(1, min(MAX_PDF_PAGES, int(max_pdf_pages)))
            if max_pdf_pages is not None
            else None
        )
        try:
            async with preview_semaphore:
                pdf_receipt = await asyncio.to_thread(
                    exporter.render_pdf_with_verification,
                    snapshot=snapshot,
                    state=state,
                    ref_no=ref_no,
                    custom_paged_html_template=custom_html_str,
                    max_pdf_pages=clamped_pages,
                )
        except WeasyPrintSsrfBlockedError as ssrf_exc:
            raise ValueError(f"WEASYPRINT_SSRF_URL_BLOCKED:{ssrf_exc}") from ssrf_exc
        except WeasyPrintPageLimitExceededError as cap_exc:
            raise OverflowError(
                f"WEASYPRINT_PAGE_CAP_EXCEEDED:{cap_exc.page_count}:{cap_exc.max_pdf_pages}:{cap_exc}"
            ) from cap_exc
        except WeasyPrintRenderTimeoutError as to_exc:
            raise TimeoutError(f"WEASYPRINT_RENDER_TIMEOUT:{to_exc}") from to_exc

        docx_bytes = await asyncio.to_thread(
            exporter.build_docx_bytes,
            snapshot=snapshot,
            state=state,
            ref_no=ref_no,
            template_docx_bytes=custom_docx_bytes,
        )
        xlsx_bytes = await asyncio.to_thread(
            exporter.build_xlsx_bytes,
            snapshot=snapshot,
            state=state,
            ref_no=ref_no,
        )
        if blob_vault is not None:
            if tenant_id is None:
                raise PermissionError("TENANT_ID_REQUIRED_FOR_PREVIEW_BLOB")
            for fmt_ext, content_type, blob_payload in (
                ("pdf", "application/pdf", pdf_receipt.pdf_bytes),
                (
                    "docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    docx_bytes,
                ),
                (
                    "xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    xlsx_bytes,
                ),
            ):
                payload_sha = hashlib.sha256(blob_payload).hexdigest()
                await blob_vault.put_claim_check_blob(
                    container_name=preview_container,
                    content_bytes=blob_payload,
                    content_type=content_type,
                    blob_name_override=f"{tenant_id}/stationery_preview/{payload_sha}.{fmt_ext}",
                    tenant_id=tenant_id,
                )
        return StationPreviewRenderArtifact(
            pdf_bytes=pdf_receipt.pdf_bytes,
            docx_bytes=docx_bytes,
            xlsx_bytes=xlsx_bytes,
            page_count=pdf_receipt.page_count,
            render_ms=pdf_receipt.render_ms,
            renderer_engine=pdf_receipt.renderer_engine,
            utf8_symbols_verified=pdf_receipt.utf8_symbols_verified,
            extracted_char_count=pdf_receipt.extracted_char_count,
            zero_truncation_verified=pdf_receipt.zero_truncation_verified,
            last_tag_verified=pdf_receipt.last_tag_verified,
            pdf_sha256=pdf_receipt.pdf_sha256,
        )

    return (
        probe_pdf_renderer_status,
        _bound_get_starter_bytes,
        _bound_render_preview_bundle,
        rasterize_preview_pdf_page_png,
    )


def _resolve_bundle_signing_seed_hex(*, role_scope: str = "WORKBENCH_GOVERNANCE") -> str | None:
    """Resolves the workload's Ed25519 signing seed hex from environment (fail-closed in cloud)."""
    if role_scope == "CANARY_VERIFIER":
        return (
            os.getenv("CANARY_NOTARY_ED25519_SEED_HEX", "").strip()
            or os.getenv("NOTARY_ED25519_SEED_HEX", "").strip()
            or None
        )
    return os.getenv("NOTARY_ED25519_SEED_HEX", "").strip() or None


def _compress_zstd_bytes(raw: bytes) -> bytes:
    import zstandard as zstd

    return zstd.ZstdCompressor(level=3).compress(raw)


def _decompress_zstd_bytes(raw: bytes) -> bytes:
    import zstandard as zstd

    return zstd.ZstdDecompressor().decompress(raw)


def _build_foundry_embedding_stack(
    *,
    foundry_endpoint: str,
    api_key: str | None = None,
    azure_cred: Any | None = None,
    provider_model_name: str = "text-embedding-3-large",
) -> tuple[EmbeddingBatchProviderPort | None, Any | None]:
    """Constructs `AzureFoundryEmbeddingBatchAdapter` (key OR Managed Identity) & router `embedding_transport`."""
    clean_ep = (foundry_endpoint or "").strip().rstrip("/")
    if not clean_ep:
        return None, None
    import httpx
    from src.adapters.driven.cartridge_store.azure_foundry_embedding_adapter import (
        AzureFoundryEmbeddingBatchAdapter,
        compute_sealed_embedding_space_id,
        normalize_decimal_vector_l2,
    )
    from src.core.shared_kernel.supply.supply_assembly_kernel_contracts import EmbeddingSpaceContract

    eff_model = (provider_model_name or "text-embedding-3-large").strip() or "text-embedding-3-large"
    eff_deployment = (
        os.getenv("AZURE_FOUNDRY_EMBEDDING_DEPLOYMENT", "").strip()
        or (
            "dep-supply-batch-embed3l-1536-southindia"
            if "supply" in clean_ep.lower()
            else "dep-demand-live-embed3l-1536-southindia"
        )
    )
    space_id = compute_sealed_embedding_space_id(provider_model_name=eff_model)
    contract = EmbeddingSpaceContract(
        embedding_space_id=space_id,
        provider_model_name=eff_model,
    )
    clean_key = (api_key or "").strip()
    if clean_key:
        http_client = httpx.AsyncClient(timeout=30.0)
        adapter = AzureFoundryEmbeddingBatchAdapter(
            http_client=http_client,
            endpoint_url=f"{clean_ep}/openai/deployments/{eff_deployment}/embeddings?api-version=2024-06-01",
            api_key=clean_key,
            contract=contract,
        )

        async def _key_transport(binding: Any, batch: Sequence[str]) -> tuple[tuple[Decimal, ...], ...]:
            _ = binding
            return await adapter.embed_texts_batch(
                tenant_id=UUID("00000000-0000-0000-0000-000000000000"),
                texts=batch,
            )

        return adapter, _key_transport

    if azure_cred is not None:
        import json as _json

        bearer_provider = _build_azure_bearer_token_provider(
            azure_cred, scope="https://cognitiveservices.azure.com/.default"
        )
        mi_http_client = httpx.AsyncClient(timeout=30.0)
        mi_adapter = AzureFoundryEmbeddingBatchAdapter(
            http_client=mi_http_client,
            endpoint_url=f"{clean_ep}/openai/deployments/{eff_deployment}/embeddings?api-version=2024-06-01",
            bearer_token_provider=bearer_provider,
            contract=contract,
        )

        async def _mi_transport(binding: Any, batch: Sequence[str]) -> tuple[tuple[Decimal, ...], ...]:
            tok = await azure_cred.get_token("https://cognitiveservices.azure.com/.default")
            dep = str(getattr(binding, "deployment_name", "") or eff_deployment).strip()
            url = f"{clean_ep}/openai/deployments/{dep}/embeddings?api-version=2024-06-01"
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {tok.token}", "Content-Type": "application/json"},
                    content=_json.dumps({"model": dep, "input": [str(t) for t in batch], "dimensions": 1536}),
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"AZURE_FOUNDRY_EMBEDDING_HTTP_ERROR:{resp.status_code}")
                parsed = _json.loads(resp.text, parse_float=Decimal, parse_int=Decimal)
                rows = sorted(list(parsed.get("data") or ()), key=lambda r: int(r.get("index", 0)))
                return tuple(
                    normalize_decimal_vector_l2(r["embedding"], dimensions=1536) for r in rows
                )

        return mi_adapter, _mi_transport

    return None, None


def build_runtime_coordinate_extractor(*, app_env: str | None = None) -> CatalogCoordinateExtractorPort:
    """Resolves the deployment-profile `CatalogCoordinateExtractorPort` (`RULE-08`)."""
    from src.adapters.driven.ocr.azure_doc_intelligence_adapter import (
        AzureDocIntelligenceLayoutAdapter,
    )
    from src.adapters.driven.ocr.local_docling_adapter import LocalDoclingPdfLayoutAdapter
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    resolved_env = (app_env if app_env is not None else os.getenv("APP_ENV", "")).strip().lower()
    explicit_backend = os.getenv("SUPPLY_PDF_EXTRACTOR_BACKEND", "").strip().lower()
    di_endpoint = os.getenv("AZURE_DOC_INTELLIGENCE_ENDPOINT", "").strip()
    di_key = (
        os.environ.get("AZURE_DOC_INTELLIGENCE_KEY")
        or os.environ.get("AZURE_DI_KEY")
        or None
    )

    if explicit_backend == "local_docling":
        return LocalDoclingPdfLayoutAdapter()
    if not di_endpoint and not evaluate_is_cloud_environment(os.environ, app_env_override=resolved_env):
        return LocalDoclingPdfLayoutAdapter()
    if not di_endpoint:
        raise RuntimeError(
            "AZURE_DOC_INTELLIGENCE_ENDPOINT is required in cloud runtime unless SUPPLY_PDF_EXTRACTOR_BACKEND=local_docling."
        )
    return AzureDocIntelligenceLayoutAdapter(
        endpoint=di_endpoint,
        app_env=resolved_env,
        dev_api_key=di_key,
        managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
    )


def build_runtime_triage_agent(*, app_env: str = "") -> CatalogCorpusTriagePort:
    """Resolves the complementary structural + strict-JSON LLM corpus triage port (`25%` Supply pool)."""
    from src.adapters.driven.catalog_ingestion.llm_triage_adapter import (
        CascadedStructuralToLlmCorpusTriageAdapter,
        StrictJsonSchemaHttpLlmTriageAdapter,
    )
    from src.adapters.driven.catalog_ingestion.structural_triage_adapter import (
        StructuralDigestAndAnchorCorpusTriageAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    structural = StructuralDigestAndAnchorCorpusTriageAdapter()
    is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
    api_key = os.getenv("AZURE_FOUNDRY_TRIAGE_API_KEY") or None
    if is_cloud and api_key:
        raise RuntimeError(
            "FATAL_SECURITY_FUSE: Static AZURE_FOUNDRY_TRIAGE_API_KEY is forbidden in cloud runtime; use Managed Identity."
        )
    foundry_ep = (
        os.getenv("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
    )
    if not foundry_ep:
        if is_cloud:
            raise RuntimeError(
                "FATAL_CLOUD_CONFIG_MISSING: AZURE_FOUNDRY_SUPPLY_ENDPOINT is required in cloud runtime for build_runtime_triage_agent."
            )
        return structural
    deployment = (
        os.getenv("AZURE_FOUNDRY_TRIAGE_DEPLOYMENT", "dep-supply-batch-gpt41-mini-southindia").strip()
        or "dep-supply-batch-gpt41-mini-southindia"
    )
    llm = StrictJsonSchemaHttpLlmTriageAdapter(
        endpoint_url=foundry_ep,
        deployment_name=deployment,
        api_key=api_key,
        use_managed_identity=is_cloud or (api_key is None),
        managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
    )
    return CascadedStructuralToLlmCorpusTriageAdapter(
        tier_b_llm_adapter=llm,
        tier_a_structural_adapter=structural,
    )


def build_runtime_demand_vision_adapter(
    *,
    model_router: CatalogModelSlotRouterPort,
    app_env: str = "",
) -> DemandVisionInspectionPort | None:
    """Resolves the Demand Azure Foundry vision adapter; fails fast in cloud if endpoint is absent."""
    from src.adapters.driven.demand_vision.foundry_demand_vision_adapter import (
        FoundryDemandVisionAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    foundry_ep = (
        os.getenv("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_ENDPOINT", "").strip()
    )
    if not foundry_ep:
        if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
            raise RuntimeError(
                "AZURE_FOUNDRY_DEMAND_ENDPOINT is required in cloud runtime for FoundryDemandVisionAdapter."
            )
        return None
    return FoundryDemandVisionAdapter(
        model_router=model_router,
        foundry_endpoint=foundry_ep,
        app_env=app_env,
        dev_api_key=os.getenv("AZURE_FOUNDRY_DEMAND_API_KEY") or None,
        managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
    )


def build_runtime_demand_slot_lifter(
    *,
    model_router: CatalogModelSlotRouterPort,
    app_env: str = "",
) -> DemandSemanticLifterPort | None:
    """Resolves the Demand Azure Foundry semantic slot lifter; fails fast in cloud if endpoint is absent."""
    from src.adapters.driven.semantic_lifter.azure_foundry_demand_slot_lifter import (
        AzureFoundryDemandSlotLifterAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    foundry_ep = (
        os.getenv("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_ENDPOINT", "").strip()
    )
    if not foundry_ep:
        if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
            raise RuntimeError(
                "AZURE_FOUNDRY_DEMAND_ENDPOINT is required in cloud runtime for AzureFoundryDemandSlotLifterAdapter."
            )
        return None
    return AzureFoundryDemandSlotLifterAdapter(
        model_router=model_router,
        foundry_endpoint=foundry_ep,
        app_env=app_env,
        dev_api_key=os.getenv("AZURE_FOUNDRY_DEMAND_API_KEY") or None,
        managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
    )


def build_runtime_blind_spot_critic(
    *,
    model_router: CatalogModelSlotRouterPort,
    app_env: str = "",
) -> BlindSpotSafetyCriticPort | None:
    """Resolves the Demand cross-family blind-spot safety critic; fails fast in cloud if endpoint is absent."""
    from src.adapters.driven.semantic_lifter.foundry_blind_spot_critic_adapter import (
        FoundryBlindSpotCriticAdapter,
    )
    from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

    foundry_ep = (
        os.getenv("AZURE_FOUNDRY_DEMAND_ENDPOINT", "").strip()
        or os.getenv("AZURE_FOUNDRY_ENDPOINT", "").strip()
    )
    if not foundry_ep:
        if evaluate_is_cloud_environment(os.environ, app_env_override=app_env):
            raise RuntimeError(
                "AZURE_FOUNDRY_DEMAND_ENDPOINT is required in cloud runtime for FoundryBlindSpotCriticAdapter."
            )
        return None
    return FoundryBlindSpotCriticAdapter(
        model_router=model_router,
        foundry_endpoint=foundry_ep,
        app_env=app_env,
        dev_api_key=os.getenv("AZURE_FOUNDRY_DEMAND_API_KEY") or None,
        managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
    )


async def run_corpus_triage_pass_helper(
    triage_repo: CorpusTriageRepositoryPort,
    triage_agent: CatalogCorpusTriagePort,
    *,
    tenant_id: UUID,
    batch_id: UUID | None = None,
    artifact_ids: Sequence[UUID] | None = None,
    include_already_triaged: bool = False,
    barrier_repo: CohortBarrierRepositoryPort | None = None,
    max_items: int | None = None,
) -> Any:
    """Delegates lock-free corpus triage + CAS slice staging to `corpus_triage_use_case`."""
    from src.core.use_cases.catalog_stewardship.corpus_triage_use_case import (
        run_corpus_triage_and_slice_staging,
    )

    return await run_corpus_triage_and_slice_staging(
        triage_repo,
        triage_agent,
        tenant_id=tenant_id,
        batch_id=batch_id,
        artifact_ids=artifact_ids,
        include_already_triaged=include_already_triaged,
        barrier_repo=barrier_repo,
        max_items=max_items,
    )


def _placeholder_bundle_seal_allowed() -> bool:
    """Operator override for the seal block on placeholder bundle inputs (`UC-13`).

    Set `QUOTATION_ALLOW_PLACEHOLDER_BUNDLE_SEAL=1` to let epochs be sealed while parts of the
    signed bundle are still placeholders. Off by default.
    """
    return os.getenv("QUOTATION_ALLOW_PLACEHOLDER_BUNDLE_SEAL", "").strip() == "1"


class _ContainerSasRoutingBlobServiceProxy:
    """Thin `BlobServiceClient`-compatible router for Contributor-mode (`deployRoleAssignments == false`) SAS URLs."""

    def __init__(
        self,
        container_clients: Mapping[str, Any],
        *,
        fallback_service_client: Any | None = None,
    ) -> None:
        self._container_clients = dict(container_clients)
        self._fallback = fallback_service_client

    def get_container_client(self, container: str) -> Any:
        client = self._container_clients.get(container)
        if client is not None:
            return client
        if self._fallback is not None:
            return self._fallback.get_container_client(container)
        raise RuntimeError(
            f"AZURE_STORAGE_SAS_CONTAINER_NOT_CONFIGURED: container '{container}' lacks SAS URL grant."
        )

    def get_blob_client(self, *, container: str, blob: str) -> Any:
        cc = self._container_clients.get(container)
        if cc is not None:
            return cc.get_blob_client(blob)
        if self._fallback is not None:
            return self._fallback.get_blob_client(container=container, blob=blob)
        raise RuntimeError(
            f"AZURE_STORAGE_SAS_CONTAINER_NOT_CONFIGURED: container '{container}' lacks SAS URL grant."
        )

    async def get_user_delegation_key(self, *args: Any, **kwargs: Any) -> Any:
        if self._fallback is not None:
            return await self._fallback.get_user_delegation_key(*args, **kwargs)
        raise RuntimeError(
            "USER_DELEGATION_KEY_UNAVAILABLE_IN_CONTAINER_SAS_MODE: Use container SAS permissions."
        )

    async def close(self) -> None:
        for cc in self._container_clients.values():
            await cc.close()
        if self._fallback is not None:
            await self._fallback.close()


def _open_worker_blob_vault(
    *,
    app_env: str,
    worker_label: str,
    blob_vault_override: Any | None = None,
    allow_holdout_sas: bool = False,
) -> tuple[Any, Any | None, Any | None]:
    if blob_vault_override is not None:
        return blob_vault_override, None, None

    from azure.storage.blob.aio import BlobServiceClient, ContainerClient
    from src.adapters.driven.blob_vault.azure_blob_vault_adapter import (
        AzureBlobClaimCheckVaultAdapter,
        assert_azurite_mode_never_runs_in_cloud,
        build_resilient_azure_async_transport,
    )

    blob_ep = os.getenv("AZURE_STORAGE_INTERNAL_ENDPOINT", "").strip()
    blob_cs = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    quarantine_sas = os.getenv("AZURE_STORAGE_QUARANTINE_SAS_URL", "").strip()
    sanitized_sas = os.getenv("AZURE_STORAGE_SANITIZED_SAS_URL", "").strip()
    cache_sas = os.getenv("AZURE_STORAGE_CACHE_SAS_URL", "").strip()
    templates_sas = os.getenv("AZURE_STORAGE_TEMPLATES_SAS_URL", "").strip()
    templates_ro_sas = os.getenv("AZURE_STORAGE_TEMPLATES_READONLY_SAS_URL", "").strip()
    dev55_ro_sas = os.getenv("AZURE_STORAGE_DEV55_READONLY_SAS_URL", "").strip()
    dev55_rw_sas = os.getenv("AZURE_STORAGE_DEV55_READWRITE_SAS_URL", "").strip()
    holdout_sas = (
        os.getenv("AZURE_STORAGE_HOLDOUT_READONLY_SAS_URL", "").strip()
        if allow_holdout_sas
        else ""
    )
    demand_quarantine_sas = os.getenv("AZURE_STORAGE_DEMAND_QUARANTINE_SAS_URL", "").strip()
    demand_sanitized_sas = os.getenv("AZURE_STORAGE_DEMAND_SANITIZED_SAS_URL", "").strip()
    demand_offers_sas = os.getenv("AZURE_STORAGE_DEMAND_OFFERS_SAS_URL", "").strip()
    sas_url_by_container = {
        k: v
        for k, v in {
            "supply-airlock-quarantine": quarantine_sas,
            "supply-sources-sanitized": sanitized_sas,
            "supply-extraction-cache": cache_sas,
            "supply-worm-templates": (
                (templates_ro_sas or templates_sas)
                if allow_holdout_sas
                else (templates_sas or templates_ro_sas)
            ),
            "demand-rfq-quarantine": demand_quarantine_sas,
            "demand-rfq-sanitized": demand_sanitized_sas,
            "demand-issued-worm-offers": demand_offers_sas,
            "eval-dev55-vault": (
                (dev55_rw_sas or dev55_ro_sas)
                if allow_holdout_sas
                else (dev55_ro_sas or dev55_rw_sas)
            ),
            "eval-blind-holdout-vault": holdout_sas,
        }.items()
        if v
    }

    if not (blob_ep or blob_cs or sas_url_by_container):
        raise RuntimeError(
            f"FATAL_CONFIG_ERROR: AZURE_STORAGE_INTERNAL_ENDPOINT or AZURE_STORAGE_CONNECTION_STRING "
            f"is mandatory for {worker_label}."
        )

    is_az = bool(blob_cs or (blob_ep.startswith("http://") and not sas_url_by_container))
    assert_azurite_mode_never_runs_in_cloud(
        "AZURITE_DEV_KEY" if is_az else "ENTRA_RBAC",
        blob_ep,
        app_env=app_env,
    )
    azure_cred: Any = None
    if blob_cs:
        az_api_ver = "2024-11-04" if ("devstoreaccount1" in blob_cs or "127.0.0.1" in blob_cs) else None
        blob_client: Any = BlobServiceClient.from_connection_string(
            blob_cs,
            api_version=az_api_ver,
            transport=build_resilient_azure_async_transport(),
        )
    elif sas_url_by_container:
        transport = build_resilient_azure_async_transport()
        container_clients = {
            cname: ContainerClient.from_container_url(sas_url, transport=transport)
            for cname, sas_url in sas_url_by_container.items()
        }
        blob_client = _ContainerSasRoutingBlobServiceProxy(container_clients)
    elif is_az:
        azurite_cs = (
            "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
            "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
            f"BlobEndpoint={blob_ep};"
        )
        blob_client = BlobServiceClient.from_connection_string(
            azurite_cs,
            api_version="2024-11-04",
            transport=build_resilient_azure_async_transport(),
        )
    else:
        from azure.identity.aio import DefaultAzureCredential

        azure_cred = DefaultAzureCredential(
            managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None,
            transport=build_resilient_azure_async_transport(
                block_size=65_536, read_timeout=20.0
            ),
        )
        blob_client = BlobServiceClient(
            account_url=blob_ep,
            credential=azure_cred,
            transport=build_resilient_azure_async_transport(),
        )
    public_sas_ep = os.getenv("AZURE_STORAGE_PUBLIC_SAS_ENDPOINT", blob_ep).strip()
    vault = AzureBlobClaimCheckVaultAdapter(
        blob_client,
        is_azurite=is_az,
        internal_endpoint=blob_ep or public_sas_ep,
        public_sas_endpoint=public_sas_ep,
    )
    return vault, blob_client, azure_cred


def get_optical_normalizer_hooks() -> tuple[int, Callable[..., Any]]:
    """Returns `(NORMALIZER_ALGO_REV, normalize_page_analyze_result)` from the driven catalog normalizer."""
    from src.adapters.driven.catalog_ingestion.coord_normalizer import (
        NORMALIZER_ALGO_REV,
        normalize_page_analyze_result,
    )

    return NORMALIZER_ALGO_REV, normalize_page_analyze_result

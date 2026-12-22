"""Inbound Worker Drain Handlers for Quarantine SAS & Optical Extraction (`src/adapters/driving/workers/ingestion_drain_handlers.py`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 4: Inbound Worker Task Handlers]
- Is It a Sidecar?: NO (pure inbound task-drain library operating strictly over Ring 3A Driven Ports
  and Ring 2 Context Contracts, with zero imports from `src.bootstrap` or `src.adapters.driven`).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import hashlib
import io
import json
import os
import signal
import socket
from typing import Any
from uuid import UUID, uuid4

from src.core.contexts.catalog_stewardship.ingestion.optical_metrology_policy import (
    SupplyOpticalPolicyProfile,
)
from src.core.contexts.catalog_stewardship.ingestion.pdf_pathology_policy import (
    EnvelopeVerdictKind,
)
from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
    SupplyArtifactClass,
    infer_mime_type_from_path,
    verify_artifact_magic_header_bytes,
)
from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import ReExtractMode
from src.core.contexts.platform_operations.fenced_job_lease_policy import (
    StaleLeaseFencedError,
)
from src.core.contexts.platform_operations.finops_calculator import (
    FinOpsCacheDisposition,
    FinOpsEconomicPlane,
    FinOpsLifecycleCohort,
    FinOpsUsagePulseInput,
    compute_call_cost_micros,
)
from src.core.ports.driven.catalog_ingestion_ports import (
    CatalogIngestionRepositoryPort,
    QuarantineUploadVaultPort,
)
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
    OpticalExtractionRepositoryPort,
    PersistedUnitCheckpointInput,
)
from src.core.ports.driven.pdf_sandbox_ports import (
    SandboxedMediaParserPort,
    SandboxedRenderedPageUnit,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids


def resolve_port_method(target: Any, primary_name: str, fallback_name: str) -> Callable[..., Any]:
    fn = getattr(target, primary_name, None) or getattr(target, fallback_name, None)
    if not callable(fn):
        raise AttributeError(
            f"Port {type(target).__name__} implements neither '{primary_name}' nor '{fallback_name}'."
        )
    return fn


class PreemptionSignalTrap:
    """Cooperative `SIGTERM`/`SIGINT` flag for `/usr/bin/tini` scale-to-zero ACA Jobs (`G-Test 3`)."""

    def __init__(self) -> None:
        self._preempt_requested: bool = False
        self._last_signal: int | None = None

    @property
    def preempt_requested(self) -> bool:
        return self._preempt_requested

    @property
    def last_signal(self) -> int | None:
        return self._last_signal

    def request_preemption(self, signum: int = 15, _frame: Any = None) -> None:
        self._preempt_requested = True
        self._last_signal = int(signum)

    def install_posix_handlers(self) -> None:
        for sig_name in ("SIGTERM", "SIGINT"):
            sig_obj = getattr(signal, sig_name, None)
            if sig_obj is not None:
                try:
                    signal.signal(sig_obj, self.request_preemption)
                except (ValueError, OSError):
                    pass


@dataclass(frozen=True, slots=True)
class QuarantineSasVerificationReport:
    """Summary returned after draining quarantine SAS arrivals (`Q-S1P-11`)."""

    worker_id: str
    claimed_count: int
    verified_w2_count: int
    quarantined_mismatch_count: int
    stale_fenced_abort_count: int


def _extract_staging_blob_name_from_uri(quarantine_uri: str | None) -> str:
    if not quarantine_uri:
        raise ValueError("Missing quarantine_blob_uri on SAS ingestion job.")
    prefix = "blob://supply-airlock-quarantine/"
    if quarantine_uri.startswith(prefix):
        return quarantine_uri[len(prefix) :]
    return quarantine_uri


async def drain_quarantine_sas_verifications_once(
    intake_repo: CatalogIngestionRepositoryPort,
    quarantine_vault: QuarantineUploadVaultPort,
    *,
    tenant_ids: tuple[UUID, ...] = (),
    worker_id: str | None = None,
    batch_id_filter: UUID | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
    max_jobs_cap: int = 200,
) -> QuarantineSasVerificationReport:
    """Streams unverified SAS blobs, verifies `SHA-256` + magic bytes, and parks verified arrivals."""
    resolved_worker = worker_id or f"sas-verifier-{socket.gethostname()}-{os.getpid()}"
    claimed = 0
    verified = 0
    quarantined = 0
    fenced = 0

    quarantine_mismatch_fn = resolve_port_method(
        intake_repo,
        "quarantine_sas_digest_mismatch",
        "quarantine_stage_w2_sas_mismatch",
    )
    complete_verify_fn = resolve_port_method(
        intake_repo,
        "complete_quarantine_sas_verification",
        "complete_stage_w2_sas_verification",
    )

    while claimed < max_jobs_cap and tenant_ids:
        if preemption_trap is not None and preemption_trap.preempt_requested:
            break
        claimed_in_round = False
        for tid in tenant_ids:
            if preemption_trap is not None and preemption_trap.preempt_requested:
                break
            job = await intake_repo.claim_next_unverified_sas_job(
                tid,
                worker_id=resolved_worker,
                lease_ttl_seconds=90,
                batch_id_filter=batch_id_filter,
            )
            if job is None:
                continue

            claimed_in_round = True
            claimed += 1
            job_uuid = UUID(job.job_id)
            mime_val = infer_mime_type_from_path(job.relative_path)
            art_cls = SupplyArtifactClass(job.artifact_class)

            try:
                staging_blob_name = _extract_staging_blob_name_from_uri(job.quarantine_blob_uri)
                receipt, head_bytes = (
                    await quarantine_vault.stream_rehash_and_promote_quarantine_sas_blob(
                        tenant_id=tid,
                        staging_blob_name=staging_blob_name,
                        expected_sha256_hex=job.client_claimed_sha256,
                        content_type=mime_val,
                    )
                )
                magic_ok, magic_reason = verify_artifact_magic_header_bytes(
                    art_cls,
                    job.relative_path,
                    head_bytes,
                )
                if not magic_ok:
                    try:
                        del_fn = getattr(quarantine_vault, "delete_unsealed_blob", None)
                        if callable(del_fn):
                            await del_fn(
                                container_name=receipt.container_name,
                                blob_name=receipt.blob_name,
                            )
                    except Exception:
                        pass
                    await quarantine_mismatch_fn(
                        tenant_id=tid,
                        job_id=job_uuid,
                        lease_token=job.lease_token,
                        error_code=f"STAGE_W2_MAGIC_HEADER_SPOOF:{magic_reason}",
                        verified_sha256_hex=receipt.sha256_hex,
                    )
                    quarantined += 1
                    continue

                await complete_verify_fn(
                    tenant_id=tid,
                    job_id=job_uuid,
                    lease_token=job.lease_token,
                    verified_sha256_hex=receipt.sha256_hex,
                    verified_quarantine_uri=receipt.claim_check_uri,
                    declared_mime_type=mime_val,
                    actor_display="SAS Verified Arrival",
                )
                verified += 1
            except StaleLeaseFencedError:
                fenced += 1
            except (FileNotFoundError, ValueError, RuntimeError) as sec_exc:
                if isinstance(sec_exc, RuntimeError) and type(sec_exc).__name__ not in (
                    "BlobDigestIntegrityError",
                    "BlobOversizeStreamError",
                ):
                    raise
                try:
                    await quarantine_mismatch_fn(
                        tenant_id=tid,
                        job_id=job_uuid,
                        lease_token=job.lease_token,
                        error_code=(
                            f"STAGE_W2_QUARANTINE_REJECTED:{type(sec_exc).__name__}:{sec_exc}"
                        ),
                    )
                    quarantined += 1
                except StaleLeaseFencedError:
                    fenced += 1

        if not claimed_in_round:
            break

    return QuarantineSasVerificationReport(
        worker_id=resolved_worker,
        claimed_count=claimed,
        verified_w2_count=verified,
        quarantined_mismatch_count=quarantined,
        stale_fenced_abort_count=fenced,
    )


@dataclass(frozen=True, slots=True)
class OpticalExtractionDrainReport:
    """Structured receipt returned after draining `300 DPI` + `unit_sha256` optical jobs (`CA-05`)."""

    worker_id: str
    extractor_fingerprint: str
    claimed_jobs_count: int
    completed_jobs_count: int
    halted_jobs_count: int
    budget_paused_jobs_count: int
    stale_fenced_abort_count: int
    billed_pages_count: int
    cache_hit_pages_count: int
    renormalized_pages_count: int
    billed_micro_inr: int
    avoided_micro_inr: int
    preempted_early: bool


def parse_claim_check_uri(claim_check_uri: str) -> tuple[str, str]:
    """Splits `'blob://{container}/{blob_name}'` into `(container_name, blob_name)`."""
    prefix = "blob://"
    if not claim_check_uri or not claim_check_uri.startswith(prefix):
        raise ValueError(f"Invalid claim_check_uri '{claim_check_uri}'.")
    rest = claim_check_uri[len(prefix) :]
    sep_idx = rest.find("/")
    if sep_idx <= 0 or sep_idx >= len(rest) - 1:
        raise ValueError(f"Malformed claim_check_uri '{claim_check_uri}'.")
    return (rest[:sep_idx], rest[sep_idx + 1 :])


def _bundle_subset_pngs_as_fontless_pdf(
    units: Sequence[SandboxedRenderedPageUnit],
    *,
    resolution_dpi: int,
) -> bytes | None:
    """Packs a partial `2..N` uncached-page subset into a `0`-font raster PDF (`1` poll, `0` `/Font` poison)."""
    if len(units) < 2:
        return None
    from PIL import Image

    images: list[Any] = []
    try:
        for u in units:
            im = Image.open(io.BytesIO(u.png_300dpi_bytes)).convert("RGB")
            images.append(im)
        buf = io.BytesIO()
        images[0].save(
            buf,
            format="PDF",
            save_all=True,
            append_images=images[1:],
            resolution=max(72, int(resolution_dpi)),
        )
        return buf.getvalue()
    finally:
        for im in images:
            try:
                im.close()
            except OSError:
                pass


async def _put_verified_cache_blob(
    blob_vault: CatalogBlobVaultPort,
    *,
    container_name: str,
    content_bytes: bytes,
    content_type: str,
    blob_name_override: str,
) -> str:
    """Uploads a content-addressed Claim-Check blob and asserts non-zero verified byte length."""
    if not content_bytes:
        raise ValueError(f"Refusing to upload 0-byte blob to {container_name}/{blob_name_override}.")
    receipt = await blob_vault.put_claim_check_blob(
        container_name=container_name,
        content_bytes=content_bytes,
        content_type=content_type,
        blob_name_override=blob_name_override,
    )
    if receipt.byte_length != len(content_bytes):
        raise RuntimeError(
            f"Claim-Check byte mismatch on {receipt.claim_check_uri}: expected {len(content_bytes)}, got {receipt.byte_length}."
        )
    return receipt.claim_check_uri


async def drain_optical_extractions_once(
    optical_repo: OpticalExtractionRepositoryPort,
    blob_vault: CatalogBlobVaultPort,
    sandbox_parser: SandboxedMediaParserPort,
    coord_extractor: CatalogCoordinateExtractorPort,
    finops_port: FinOpsTelemetryPort,
    *,
    normalizer_hooks: tuple[int, Callable[..., Any]],
    tenant_ids: tuple[UUID, ...] = (),
    worker_id: str | None = None,
    batch_id_filter: UUID | None = None,
    artifact_id_filter: UUID | None = None,
    batch_cap_micro_inr: int | None = None,
    lifecycle_cohort: FinOpsLifecycleCohort = FinOpsLifecycleCohort.SUPPLY_COLD_START_SEED,
    lease_ttl_seconds: int | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
    max_jobs_cap: int = 250,
) -> OpticalExtractionDrainReport:
    """Drains `EXTRACTING_COORDINATES` PDF jobs in declarative `subbatch_pages_count` `seccomp`-isolated checkpoints."""
    normalizer_algo_rev, normalize_page_analyze_result = normalizer_hooks

    resolved_worker = worker_id or f"optical-worker-{socket.gethostname()}-{os.getpid()}"
    env_cap_raw = os.getenv("SUPPLY_W4_BATCH_CAP_MICRO_INR", "").strip()
    tenant_policies: dict[UUID, SupplyOpticalPolicyProfile] = {}

    claim_job_fn = resolve_port_method(
        optical_repo,
        "claim_next_optical_job",
        "claim_next_stage_w4_job",
    )
    halt_job_fn = resolve_port_method(
        optical_repo,
        "halt_optical_job_deterministic",
        "halt_stage_w4_job_deterministic",
    )
    checkpoint_fn = resolve_port_method(
        optical_repo,
        "checkpoint_optical_subbatch",
        "checkpoint_stage_w4_subbatch",
    )
    complete_fn = resolve_port_method(
        optical_repo,
        "complete_optical_job_quiescent",
        "complete_stage_w4_job_quiescent",
    )

    claimed_jobs = 0
    completed_jobs = 0
    halted_jobs = 0
    budget_paused_jobs = 0
    fenced_aborts = 0
    billed_pages = 0
    cache_hit_pages = 0
    renormalized_pages = 0
    total_billed_micro = 0
    total_avoided_micro = 0
    preempted = False

    while claimed_jobs < max_jobs_cap and tenant_ids:
        if preemption_trap is not None and preemption_trap.preempt_requested:
            preempted = True
            break

        claimed_in_round = False
        for tid in tenant_ids:
            if preemption_trap is not None and preemption_trap.preempt_requested:
                preempted = True
                break

            tenant_policy = tenant_policies.get(tid)
            if tenant_policy is None:
                tenant_policy = await optical_repo.get_active_optical_policy(tid)
                tenant_policies[tid] = tenant_policy

            eff_lease_ttl = (
                lease_ttl_seconds
                if lease_ttl_seconds is not None
                else tenant_policy.lease_ttl_seconds
            )
            eff_cap_micro_inr = (
                batch_cap_micro_inr
                if batch_cap_micro_inr is not None
                else (int(env_cap_raw) if env_cap_raw else tenant_policy.batch_cap_micro_inr)
            )
            subbatch_pages = max(1, tenant_policy.subbatch_pages_count)
            active_norm_ver = tenant_policy.policy_version

            job = await claim_job_fn(
                tid,
                worker_id=resolved_worker,
                lease_ttl_seconds=eff_lease_ttl,
                batch_id_filter=batch_id_filter,
                artifact_id_filter=artifact_id_filter,
            )
            if job is None:
                continue

            claimed_in_round = True
            claimed_jobs += 1
            job_uuid = UUID(job.job_id)
            batch_uuid = UUID(job.batch_id)
            art_uuid = UUID(job.artifact_id)
            _tp, w3c_trace_id, _ = parse_or_mint_w3c_trace_ids(job.w3c_traceparent)

            eff_cohort = (
                FinOpsLifecycleCohort.SUPPLY_REEXTRACT_UPGRADE
                if job.reextract_mode == ReExtractMode.UPGRADE_ENGINE_DELIBERATE
                else lifecycle_cohort
            )

            try:
                src_container, src_blob = parse_claim_check_uri(job.source_blob_uri)
                raw_pdf_bytes = await blob_vault.get_claim_check_bytes(
                    container_name=src_container,
                    blob_name=src_blob,
                )

                env_out = await sandbox_parser.inspect_or_unlock_pdf_isolated(
                    pdf_bytes=raw_pdf_bytes
                )
                if not env_out.ok or env_out.envelope is None:
                    if (
                        env_out.envelope is not None
                        and env_out.envelope.verdict
                        == EnvelopeVerdictKind.PDF_USER_PASSWORD_LOCKED
                    ):
                        await halt_job_fn(
                            tenant_id=tid,
                            job_id=job_uuid,
                            lease_token=job.lease_token,
                            target_status="AWAITING_STEWARD_TRIAGE",
                            error_code="PDF_USER_PASSWORD_LOCKED",
                        )
                    else:
                        await halt_job_fn(
                            tenant_id=tid,
                            job_id=job_uuid,
                            lease_token=job.lease_token,
                            target_status="REJECTED_CORRUPT_OR_SECURITY",
                            error_code=f"STAGE_W2_ENVELOPE_HALT:{env_out.diagnostic_code}",
                        )
                    halted_jobs += 1
                    continue

                page_count = max(1, env_out.envelope.page_count)
                working_pdf = (
                    env_out.unlocked_pdf_bytes
                    if env_out.unlocked_pdf_bytes is not None
                    else raw_pdf_bytes
                )
                if (
                    env_out.envelope.verdict == EnvelopeVerdictKind.OWNER_DRM_CLEARED
                    and env_out.unlocked_pdf_bytes is not None
                ):
                    unl_sha = hashlib.sha256(env_out.unlocked_pdf_bytes).hexdigest()
                    await _put_verified_cache_blob(
                        blob_vault,
                        container_name="supply-sources-sanitized",
                        content_bytes=env_out.unlocked_pdf_bytes,
                        content_type="application/pdf",
                        blob_name_override=f"{tid}/unlocked/{unl_sha}.pdf",
                    )

                start_page = max(1, job.completed_units + 1)
                job_halted = False
                job_budget_paused = False
                job_preempted = False

                for sub_start in range(start_page, page_count + 1, subbatch_pages):
                    if preemption_trap is not None and preemption_trap.preempt_requested:
                        preempted = True
                        job_preempted = True
                        break

                    unit_indices = tuple(
                        range(sub_start, min(sub_start + subbatch_pages, page_count + 1))
                    )
                    render_out = await sandbox_parser.render_pdf_units_isolated(
                        pdf_bytes=working_pdf,
                        unit_indices=unit_indices,
                    )
                    if not render_out.ok or not render_out.rendered_units:
                        await halt_job_fn(
                            tenant_id=tid,
                            job_id=job_uuid,
                            lease_token=job.lease_token,
                            target_status="REJECTED_CORRUPT_OR_SECURITY",
                            error_code=(
                                f"SANDBOX_RENDER_HALT:{render_out.failure_kind.value}:{render_out.diagnostic_code}"
                            ),
                        )
                        halted_jobs += 1
                        job_halted = True
                        break

                    cached_map = await optical_repo.lookup_cached_units(
                        tid,
                        engine_fingerprint=coord_extractor.engine_fingerprint,
                        unit_hashes=tuple(u.unit_sha256 for u in render_out.rendered_units),
                    )

                    uncached_units: list[SandboxedRenderedPageUnit] = []
                    tier1_hits_by_idx: dict[int, tuple[SandboxedRenderedPageUnit, Any, bool]] = {}

                    for u in render_out.rendered_units:
                        hits = cached_map.get(u.unit_sha256, ())
                        if hits and job.reextract_mode != ReExtractMode.UPGRADE_ENGINE_DELIBERATE:
                            exact_norm_hit = next(
                                (
                                    h
                                    for h in hits
                                    if h.normalizer_version == active_norm_ver
                                    and int(
                                        json.loads(h.structural_digest_json or "{}").get(
                                            "normalizer_algo_rev", 1
                                        )
                                    )
                                    == normalizer_algo_rev
                                ),
                                None,
                            )
                            if (
                                exact_norm_hit is not None
                                and job.reextract_mode == ReExtractMode.NONE_SKIP_DUPLICATE
                            ):
                                tier1_hits_by_idx[u.unit_index] = (u, exact_norm_hit, True)
                            else:
                                tier1_hits_by_idx[u.unit_index] = (u, hits[0], False)
                        else:
                            uncached_units.append(u)

                    extracted_by_idx: dict[int, Any] = {}
                    if uncached_units:
                        rate_snap = await finops_port.get_rate_card(coord_extractor.rate_card_id)
                        _, est_batch_micro = compute_call_cost_micros(
                            rate_snap,
                            ocr_pages=len(uncached_units),
                        )
                        if (
                            est_batch_micro > 0
                            and (total_billed_micro + est_batch_micro) > eff_cap_micro_inr
                        ):
                            budget_paused_jobs += 1
                            job_budget_paused = True
                            break

                        bundle_bytes = (
                            render_out.fontless_raster_pdf_bytes
                            if len(uncached_units) == len(render_out.rendered_units)
                            else _bundle_subset_pngs_as_fontless_pdf(
                                uncached_units,
                                resolution_dpi=tenant_policy.standard_raster_dpi,
                            )
                        )
                        extracted_seq = await coord_extractor.extract_uncached_batch(
                            fontless_raster_pdf_bytes=bundle_bytes,
                            units=uncached_units,
                        )
                        for ext_item in extracted_seq:
                            extracted_by_idx[ext_item.unit_index] = ext_item

                        batch_sha_sig = hashlib.sha256(
                            ":".join(u.unit_sha256 for u in uncached_units).encode("ascii")
                        ).hexdigest()[:24]
                        max_att = max((p.attempt_seq for p in extracted_seq), default=1)
                        max_lat = max((p.latency_ms for p in extracted_seq), default=1)

                        billed_rec = await finops_port.record_usage_pulse_autocommit(
                            FinOpsUsagePulseInput(
                                usage_event_id=uuid4(),
                                tenant_id=tid,
                                idempotency_call_key=(
                                    f"w4-ocr:{tid}:gen{job.extraction_gen}:"
                                    f"{coord_extractor.engine_fingerprint}:{batch_sha_sig}:att{max_att}"
                                ),
                                economic_plane=FinOpsEconomicPlane.SUPPLY_SIDE,
                                lifecycle_cohort=eff_cohort,
                                operation_stage="STAGE_W4_PDF_LAYOUT_OCR",
                                cache_disposition=FinOpsCacheDisposition.BILLED_CLOUD_CALL,
                                w3c_trace_id=w3c_trace_id,
                                w3c_span_id=uuid4().hex[:16],
                                rate_card_id=coord_extractor.rate_card_id,
                                http_status_code=200,
                                latency_ms=max_lat,
                                attempt_seq=max_att,
                                ocr_pages_count=len(uncached_units),
                                supply_batch_id=batch_uuid,
                                supply_job_id=job_uuid,
                                supply_artifact_id=art_uuid,
                            )
                        )
                        billed_pages += len(uncached_units)
                        total_billed_micro += billed_rec.billed_cost_micro_inr
                        delta_fn = getattr(optical_repo, "record_finops_artifact_delta", None)
                        if callable(delta_fn):
                            delta_fn(
                                tid,
                                art_uuid,
                                billed_pages=len(uncached_units),
                                billed_micro_inr=billed_rec.billed_cost_micro_inr,
                            )

                    persisted_units: list[PersistedUnitCheckpointInput] = []
                    for u in render_out.rendered_units:
                        if u.unit_index in tier1_hits_by_idx:
                            _, cached_hit, is_full_hit = tier1_hits_by_idx[u.unit_index]
                            raw_c, raw_b = parse_claim_check_uri(cached_hit.raw_engine_blob_uri)
                            cached_raw_zst = await blob_vault.get_claim_check_bytes(
                                container_name=raw_c,
                                blob_name=raw_b,
                            )
                            png_uri = cached_hit.png_blob_uri or await _put_verified_cache_blob(
                                blob_vault,
                                container_name="supply-extraction-cache",
                                content_bytes=u.png_300dpi_bytes,
                                content_type="image/png",
                                blob_name_override=f"{tid}/pages/{u.unit_sha256}.png",
                            )
                            (
                                norm_anchors,
                                inline_sql_jsons,
                                new_anchors_zst,
                                struct_digest_json,
                                page_conf_bps,
                                _angle_cdeg,
                                _watermarks,
                            ) = normalize_page_analyze_result(
                                raw_vendor_json_zst=cached_raw_zst,
                                unit_index=u.unit_index,
                                unit_sha256=u.unit_sha256,
                                artifact_id_seed=job.artifact_id,
                                effective_dpi=u.effective_dpi,
                                text_layer_corrupt=u.text_layer_corrupt,
                                native_spans=u.native_spans,
                                vector_grid_hints=u.vector_grid_hints,
                                policy=tenant_policy,
                            )
                            if is_full_hit:
                                anchors_uri = cached_hit.anchors_blob_uri
                                disp_label = "CACHE_HIT_AVOIDED"
                                cache_hit_pages += 1
                            else:
                                anc_sha = hashlib.sha256(new_anchors_zst).hexdigest()
                                anchors_uri = await _put_verified_cache_blob(
                                    blob_vault,
                                    container_name="supply-extraction-cache",
                                    content_bytes=new_anchors_zst,
                                    content_type="application/zstd",
                                    blob_name_override=(
                                        f"{tid}/anchors/{u.unit_sha256[:16]}-v{active_norm_ver}-{anc_sha}.anchors.json.zst"
                                    ),
                                )
                                disp_label = "RENORMALIZED_ZERO_OCR"
                                renormalized_pages += 1

                            avoid_rec = await finops_port.record_usage_pulse_autocommit(
                                FinOpsUsagePulseInput(
                                    usage_event_id=uuid4(),
                                    tenant_id=tid,
                                    idempotency_call_key=(
                                        f"w4-avoided:{tid}:{job.artifact_id}:gen{job.extraction_gen}:"
                                        f"u{u.unit_index}:{u.unit_sha256[:16]}:{job.job_id}"
                                    ),
                                    economic_plane=FinOpsEconomicPlane.SUPPLY_SIDE,
                                    lifecycle_cohort=eff_cohort,
                                    operation_stage="STAGE_W4_UNIT_SHA256_CACHE_HIT",
                                    cache_disposition=FinOpsCacheDisposition.CACHE_HIT_AVOIDED,
                                    w3c_trace_id=w3c_trace_id,
                                    w3c_span_id=uuid4().hex[:16],
                                    rate_card_id=coord_extractor.rate_card_id,
                                    http_status_code=200,
                                    latency_ms=1,
                                    attempt_seq=1,
                                    ocr_pages_count=1,
                                    supply_batch_id=batch_uuid,
                                    supply_job_id=job_uuid,
                                    supply_artifact_id=art_uuid,
                                )
                            )
                            total_avoided_micro += avoid_rec.avoided_cost_micro_inr
                            delta_fn = getattr(optical_repo, "record_finops_artifact_delta", None)
                            if callable(delta_fn):
                                delta_fn(
                                    tid,
                                    art_uuid,
                                    avoided_pages=1,
                                    avoided_micro_inr=avoid_rec.avoided_cost_micro_inr,
                                )

                            sig_flags_json = json.dumps(
                                {
                                    "width_px": u.width_px,
                                    "height_px": u.height_px,
                                    "effective_dpi": u.effective_dpi,
                                    "page_rotation_deg": u.page_rotation_deg,
                                    "text_layer_corrupt": u.text_layer_corrupt,
                                    "gibberish_ratio_bps": u.gibberish_ratio_bps,
                                    "triggered_signals": list(u.triggered_signals),
                                    "has_invisible_tr3_ghost": u.has_invisible_tr3_ghost,
                                    "cache_disposition": disp_label,
                                },
                                separators=(",", ":"),
                            )
                            persisted_units.append(
                                PersistedUnitCheckpointInput(
                                    unit_index=u.unit_index,
                                    unit_sha256=u.unit_sha256,
                                    engine_fingerprint=coord_extractor.engine_fingerprint,
                                    normalizer_version=active_norm_ver,
                                    png_blob_uri=png_uri,
                                    raw_engine_blob_uri=cached_hit.raw_engine_blob_uri,
                                    anchors_blob_uri=anchors_uri,
                                    structural_digest_json=struct_digest_json,
                                    optical_signal_flags_json=sig_flags_json,
                                    optical_conf_bps=page_conf_bps,
                                    anchors=norm_anchors,
                                    inline_coord_payloads_json=inline_sql_jsons,
                                )
                            )
                        else:
                            ext_payload = extracted_by_idx[u.unit_index]
                            png_uri = await _put_verified_cache_blob(
                                blob_vault,
                                container_name="supply-extraction-cache",
                                content_bytes=u.png_300dpi_bytes,
                                content_type="image/png",
                                blob_name_override=f"{tid}/pages/{u.unit_sha256}.png",
                            )
                            raw_sha = hashlib.sha256(ext_payload.raw_vendor_json_zst).hexdigest()
                            raw_uri = await _put_verified_cache_blob(
                                blob_vault,
                                container_name="supply-extraction-cache",
                                content_bytes=ext_payload.raw_vendor_json_zst,
                                content_type="application/zstd",
                                blob_name_override=(
                                    f"{tid}/raw/{u.unit_sha256[:16]}-{raw_sha}.raw.json.zst"
                                ),
                            )
                            (
                                norm_anchors,
                                inline_sql_jsons,
                                anchors_zst,
                                struct_digest_json,
                                page_conf_bps,
                                _angle_cdeg,
                                _watermarks,
                            ) = normalize_page_analyze_result(
                                raw_vendor_json_zst=ext_payload.raw_vendor_json_zst,
                                unit_index=u.unit_index,
                                unit_sha256=u.unit_sha256,
                                artifact_id_seed=job.artifact_id,
                                effective_dpi=u.effective_dpi,
                                text_layer_corrupt=u.text_layer_corrupt,
                                native_spans=u.native_spans,
                                vector_grid_hints=u.vector_grid_hints,
                                policy=tenant_policy,
                            )
                            anc_sha = hashlib.sha256(anchors_zst).hexdigest()
                            anchors_uri = await _put_verified_cache_blob(
                                blob_vault,
                                container_name="supply-extraction-cache",
                                content_bytes=anchors_zst,
                                content_type="application/zstd",
                                blob_name_override=(
                                    f"{tid}/anchors/{u.unit_sha256[:16]}-v{active_norm_ver}-{anc_sha}.anchors.json.zst"
                                ),
                            )
                            sig_flags_json = json.dumps(
                                {
                                    "width_px": u.width_px,
                                    "height_px": u.height_px,
                                    "effective_dpi": u.effective_dpi,
                                    "page_rotation_deg": u.page_rotation_deg,
                                    "text_layer_corrupt": u.text_layer_corrupt,
                                    "gibberish_ratio_bps": u.gibberish_ratio_bps,
                                    "triggered_signals": list(u.triggered_signals),
                                    "has_invisible_tr3_ghost": u.has_invisible_tr3_ghost,
                                    "input_modality": ext_payload.input_modality,
                                    "cache_disposition": "BILLED_CLOUD_CALL",
                                },
                                separators=(",", ":"),
                            )
                            persisted_units.append(
                                PersistedUnitCheckpointInput(
                                    unit_index=u.unit_index,
                                    unit_sha256=u.unit_sha256,
                                    engine_fingerprint=coord_extractor.engine_fingerprint,
                                    normalizer_version=active_norm_ver,
                                    png_blob_uri=png_uri,
                                    raw_engine_blob_uri=raw_uri,
                                    anchors_blob_uri=anchors_uri,
                                    structural_digest_json=struct_digest_json,
                                    optical_signal_flags_json=sig_flags_json,
                                    optical_conf_bps=page_conf_bps,
                                    anchors=norm_anchors,
                                    inline_coord_payloads_json=inline_sql_jsons,
                                )
                            )

                    await checkpoint_fn(
                        tenant_id=tid,
                        job_id=job_uuid,
                        artifact_id=art_uuid,
                        extraction_gen=job.extraction_gen,
                        lease_token=job.lease_token,
                        lease_ttl_seconds=eff_lease_ttl,
                        completed_units=unit_indices[-1],
                        total_units=page_count,
                        units=tuple(persisted_units),
                    )

                if not job_halted and not job_budget_paused and not job_preempted:
                    ext_ver_label = f"{coord_extractor.engine_fingerprint}|norm-v{active_norm_ver}"
                    await complete_fn(
                        tenant_id=tid,
                        job_id=job_uuid,
                        artifact_id=art_uuid,
                        extraction_gen=job.extraction_gen,
                        lease_token=job.lease_token,
                        page_count=page_count,
                        extractor_version=ext_ver_label,
                    )
                    completed_jobs += 1

                if job_budget_paused:
                    break

            except StaleLeaseFencedError:
                fenced_aborts += 1

        if preempted or not claimed_in_round:
            break

    return OpticalExtractionDrainReport(
        worker_id=resolved_worker,
        extractor_fingerprint=coord_extractor.engine_fingerprint,
        claimed_jobs_count=claimed_jobs,
        completed_jobs_count=completed_jobs,
        halted_jobs_count=halted_jobs,
        budget_paused_jobs_count=budget_paused_jobs,
        stale_fenced_abort_count=fenced_aborts,
        billed_pages_count=billed_pages,
        cache_hit_pages_count=cache_hit_pages,
        renormalized_pages_count=renormalized_pages,
        billed_micro_inr=total_billed_micro,
        avoided_micro_inr=total_avoided_micro,
        preempted_early=preempted,
    )

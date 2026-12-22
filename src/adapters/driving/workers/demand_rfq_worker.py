"""Scale-to-Zero Demand RFQ, Proposal Issuance & Buyer RFI Outbox Worker (`Q-DS-20`, `Q-DS-21`, `Q-DS-37`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 6: Document Rendering & Export x Col 4: Scale-to-Zero ACA Event-Driven Job]
- Is It a Sidecar?: HYBRID (`0` `src.adapters.driven.*` imports; pure DI over Ring 3A Driven Ports,
  offloading synchronous document/workbook projection via `asyncio.to_thread`, locking issued bytes
  under 7-year WORM retention in `demand-issued-worm-offers`, and strictly honoring Wall-2 zero auto-send).
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import socket
import sys
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable
from uuid import UUID, uuid4

import zstandard as zstd

from src.adapters.driving.workers.ingestion_drain_handlers import PreemptionSignalTrap
from src.bootstrap.runtime_env_contract import validate_required_cloud_workload_env
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.ports.driven.fenced_job_queue_ports import (
    DemandOutboxConsumerPort,
    DemandOutboxEventRecord,
    DemandRfqJobDispatcherPort,
    DemandRfqJobRecord,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.proposal_outbox_renderer_port import (
    ConsolidatedRfiQuestionItem,
    RfiClarificationPackRendererPort,
    RfiExportFormat,
    build_issued_rfi_worm_blob_key,
    build_rfi_draft_blob_key,
)
from src.core.ports.driven.proposal_release_ports import (
    PersistedProposalRenderRecord,
    PortalTurnaroundWriterPort,
    ProposalBundleProjectorPort,
    ProposalIssuanceRepositoryPort,
    ProposalProjectionInput,
)
from src.core.shared_kernel.demand.demand_pg_pool_budget import PgPoolWorkloadRole
from src.core.shared_kernel.proposal_release_contracts import (
    BilateralDeviationEntry,
    PortalTurnaroundFormatKind,
    PreIssuanceReleaseGateReport,
    ProposalEnvelopeMode,
    ReleaseGateCheckCode,
    ReleaseGateFinding,
    ReleaseGateSeverity,
    RenderedProposalBytesBundle,
    ResolvedChannelStationeryBinding,
    SoRKycProfile,
    TaxRegimeDetermination,
    TurnaroundCellWriteSpec,
    WarrantyClauseSelection,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    PrincipalKind,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.workflow_trace_contracts import (
    TracePropagationContext,
    bind_active_trace_context,
    format_w3c_traceparent,
    mint_random_span_id,
    mint_random_trace_id,
    parse_w3c_traceparent,
    reset_active_trace_context,
)
from src.core.shared_kernel.primitives import (
    TenantId,
    bind_tenant_execution_context,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.worm_ledger import (
    DEMAND_WORM_OFFERS_CONTAINER,
    build_lifted_envelope_worm_blob_key,
    canonicalize_jcs_bytes,
)
from src.core.use_cases.quotation.execute_copilot_turn_use_case import (
    CopilotTurnExecutionCommand,
    ExecuteCopilotTurnUseCase,
)
from src.core.use_cases.quotation.issue_frozen_quote_use_case import (
    IssuanceReleaseContextReadPort,
    _default_kyc_profile,
    _default_tax_regime,
    _default_warranty_selections,
)

WORKLOAD_ROLE: PgPoolWorkloadRole = PgPoolWorkloadRole.DEMAND_RFQ_WORKER
DEMAND_SANITIZED_CONTAINER: str = "demand-rfq-sanitized"
CELL_AUDIT_INLINE_MAX_BYTES: int = 65_536
DEFAULT_WORM_RETENTION_YEARS: int = 7

from src.core.shared_kernel.wall1_commercial_scrubber import WALL1_FORBIDDEN_COMMERCIAL_RE

_SAFE_REV_LABEL_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,15}\Z", re.ASCII)
_WALL1_CURRENCY_RE = WALL1_FORBIDDEN_COMMERCIAL_RE
_SUPPORTED_JOB_KINDS: frozenset[str] = frozenset(
    {
        "PACKET_AIRLOCK_AND_LIFT",
        "COPILOT_SYNTHESIS_TURN",
        "PROPOSAL_OUTBOX_RENDER",
        "RFI_PACK_RENDER",
    }
)

_DOCX_MEDIA_TYPE: str = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
_PDF_MEDIA_TYPE: str = "application/pdf"
_XLSX_MEDIA_TYPE: str = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
_ZSTD_JSON_MEDIA_TYPE: str = "application/zstd"

PostRenderReleaseGateEvaluatorFn = Callable[
    [ProposalProjectionInput, RenderedProposalBytesBundle],
    PreIssuanceReleaseGateReport,
]


@dataclass(frozen=True, slots=True)
class TurnaroundArtifactRenderRequest:
    """Immutable command describing one buyer portal turnaround file to populate during issuance."""

    format_kind: PortalTurnaroundFormatKind
    source_artifact_id: UUID
    airlock_disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    source_sanitized_blob_uri: str
    redacted_projection_blob_uri: str | None
    source_bytes: bytes
    source_encoding: str
    cell_writes: tuple[TurnaroundCellWriteSpec, ...]
    commercial_remark_placeholder: str
    locked_header_regexes: tuple[str, ...]
    expected_tag_labels: frozenset[str]
    pricing_in_scope: bool = False
    deviation_round_column_header_regexes: tuple[str, ...] = ()
    required_deviation_ids: frozenset[str] = frozenset()


def _attach_otel_parent_context(traceparent: str | None) -> Any:
    if not traceparent or not (
        "opentelemetry" in sys.modules
        or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    ):
        return None
    otel_ctx = _extract_otel_parent_context(traceparent)
    if otel_ctx is None:
        return None
    try:
        from opentelemetry import context as otel_context

        return otel_context.attach(otel_ctx)
    except Exception:
        return None


def _detach_otel_parent_context(token: Any) -> None:
    if token is None:
        return
    try:
        from opentelemetry import context as otel_context

        otel_context.detach(token)
    except Exception:
        pass


@dataclass(frozen=True, slots=True)
class RfiPackRenderReceipt:
    """Receipt returned after rendering and storing `.docx`/`.pdf`/`.xlsx` Buyer RFI clarification packs."""

    tenant_id: UUID
    quote_case_uuid: UUID
    revision_label: str
    rfi_pack_id: UUID
    rfi_pack_seq: int
    is_issued_worm: bool
    docx_blob_uri: str
    docx_sha256: str
    pdf_blob_uri: str
    pdf_sha256: str
    xlsx_blob_uri: str
    xlsx_sha256: str
    worm_retain_until_utc: str | None
    auto_sent_to_buyer: bool = False


def _validate_revision_label(revision_label: str) -> str:
    clean = (revision_label or "").strip()
    if ".." in clean or not _SAFE_REV_LABEL_RE.fullmatch(clean):
        raise ValueError(f"INVALID_REVISION_LABEL:{revision_label!r}")
    return clean


def _compute_worm_retain_until_iso(retention_years: int) -> str:
    years = max(1, int(retention_years))
    return (datetime.now(timezone.utc) + timedelta(days=365 * years + 2)).isoformat()


def _default_post_render_release_gate(
    projection_input: ProposalProjectionInput,
    bundle: RenderedProposalBytesBundle,
) -> PreIssuanceReleaseGateReport:
    """Deterministic post-render verification gate blocking Wall-1 / Check C8 / KYC / digest defects."""
    findings: list[ReleaseGateFinding] = []

    if not bundle.check_c8_verified:
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="POST_RENDER_CHECK_C8_REQUIRED",
                message="Rendered proposal bundle failed Check C8 mandatory 6-anchor verification.",
            )
        )

    if (
        hashlib.sha256(bundle.docx_bytes).hexdigest() != bundle.docx_sha256
        or hashlib.sha256(bundle.pdf_bytes).hexdigest() != bundle.pdf_sha256
        or hashlib.sha256(bundle.xlsx_bytes).hexdigest() != bundle.xlsx_sha256
    ):
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="POST_RENDER_DIGEST_PARITY",
                message="Rendered artifact SHA-256 digest mismatch detected prior to WORM upload.",
            )
        )

    if not projection_input.kyc_profile.legal_entity_name.strip():
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="POST_RENDER_KYC_NON_EMPTY",
                message="Supplier KYC legal entity name is blank.",
            )
        )

    if projection_input.envelope_mode is ProposalEnvelopeMode.TECHNICAL_ONLY_UNPRICED:
        rendered_surfaces: list[str] = [
            projection_input.quote_reference_no,
            projection_input.kyc_profile.legal_entity_name,
            projection_input.tax_regime.rendered_tax_clause_text,
            *(projection_input.kyc_profile.registered_address_lines or ()),
        ]
        for raw_blob in (bundle.docx_bytes, bundle.pdf_bytes, bundle.xlsx_bytes):
            if raw_blob:
                rendered_surfaces.append(raw_blob.decode("latin-1", errors="ignore"))
        if any(_WALL1_CURRENCY_RE.search(surface) for surface in rendered_surfaces if surface):
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.WALL1_PRICE_AND_CURRENCY_HOMOGENEITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="POST_RENDER_WALL1_CURRENCY_FREE",
                    message="Wall-1 commercial/currency token detected across rendered proposal surfaces.",
                )
            )

    if not findings:
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.WALL1_PRICE_AND_CURRENCY_HOMOGENEITY,
                severity=ReleaseGateSeverity.GREEN,
                rule_id="POST_RENDER_RELEASE_GATE_PASS",
                message="Post-render Wall-1, Check C8, digest parity, and KYC checks passed.",
            )
        )

    report_payload = {
        "quote_case_uuid": str(projection_input.quote_case_uuid),
        "revision_label": projection_input.revision_label,
        "phase_label": "POST_RENDER",
        "docx_sha256": bundle.docx_sha256,
        "pdf_sha256": bundle.pdf_sha256,
        "xlsx_sha256": bundle.xlsx_sha256,
        "findings": [
            {
                "check_code": f.check_code.value,
                "severity": f.severity.value,
                "rule_id": f.rule_id,
                "message": f.message,
            }
            for f in findings
        ],
    }
    report_sha = hashlib.sha256(canonicalize_jcs_bytes(report_payload)).hexdigest()
    return PreIssuanceReleaseGateReport(
        quote_case_uuid=projection_input.quote_case_uuid,
        revision_label=projection_input.revision_label,
        phase_label="POST_RENDER",
        findings=tuple(findings),
        report_sha256=report_sha,
    )


class ProposalIssuanceOutboxWorker:
    """Async outbox worker rendering proposals & portal turnarounds into 7-year WORM storage (Wall-2 zero auto-send)."""

    def __init__(
        self,
        *,
        bundle_projector: ProposalBundleProjectorPort,
        issuance_repo: ProposalIssuanceRepositoryPort,
        blob_vault: CatalogBlobVaultPort,
        turnaround_writers: Mapping[PortalTurnaroundFormatKind, PortalTurnaroundWriterPort] = MappingProxyType(
            {}
        ),
        release_gate_evaluator: PostRenderReleaseGateEvaluatorFn | None = None,
        worm_retention_years: int = DEFAULT_WORM_RETENTION_YEARS,
    ) -> None:
        self._bundle_projector = bundle_projector
        self._issuance_repo = issuance_repo
        self._blob_vault = blob_vault
        self._turnaround_writers = MappingProxyType(dict(turnaround_writers))
        self._release_gate_evaluator = (
            release_gate_evaluator or _default_post_render_release_gate
        )
        self._worm_retention_years = max(1, int(worm_retention_years))

    async def _upload_and_worm_lock(
        self,
        *,
        tenant_id: UUID,
        blob_name: str,
        content_bytes: bytes,
        content_type: str,
        retain_until_utc_iso: str,
    ) -> str:
        receipt = await self._blob_vault.put_claim_check_blob(
            container_name=DEMAND_WORM_OFFERS_CONTAINER,
            content_bytes=content_bytes,
            content_type=content_type,
            blob_name_override=blob_name,
            tenant_id=tenant_id,
        )
        await self._blob_vault.arm_epoch_worm_lock(
            container_name=DEMAND_WORM_OFFERS_CONTAINER,
            blob_name=receipt.blob_name,
            version_id=receipt.version_id,
            retain_until_utc_iso=retain_until_utc_iso,
        )
        return receipt.claim_check_uri

    async def process_proposal_render_outbox_event_async(
        self,
        *,
        projection_input: ProposalProjectionInput,
        turnaround_requests: tuple[TurnaroundArtifactRenderRequest, ...] = (),
        idempotency_key: str | None = None,
        traceparent: str | None = None,
    ) -> tuple[PersistedProposalRenderRecord, PreIssuanceReleaseGateReport, tuple[UUID, ...]]:
        """Projects bundle off event loop (`asyncio.to_thread`), runs post-render gate, locks 7-year WORM (`0` auto-send)."""
        if projection_input.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PROPOSAL_OUTBOX")

        otel_tok = _attach_otel_parent_context(traceparent)
        try:
            return await self._process_proposal_render_outbox_attached_async(
                projection_input=projection_input,
                turnaround_requests=turnaround_requests,
                idempotency_key=idempotency_key,
            )
        finally:
            _detach_otel_parent_context(otel_tok)

    async def _process_proposal_render_outbox_attached_async(
        self,
        *,
        projection_input: ProposalProjectionInput,
        turnaround_requests: tuple[TurnaroundArtifactRenderRequest, ...] = (),
        idempotency_key: str | None = None,
    ) -> tuple[PersistedProposalRenderRecord, PreIssuanceReleaseGateReport, tuple[UUID, ...]]:

        rev_clean = _validate_revision_label(projection_input.revision_label)
        tid_lower = str(projection_input.tenant_id).lower()
        case_lower = str(projection_input.quote_case_uuid).lower()

        bundle = await asyncio.to_thread(
            self._bundle_projector.project_technical_proposal_bundle,
            projection_input,
        )

        gate_report = self._release_gate_evaluator(projection_input, bundle)
        eff_idem_key = (
            idempotency_key.strip().lower()
            if idempotency_key and len(idempotency_key.strip()) == 64
            else hashlib.sha256(
                f"{tid_lower}|{case_lower}|{projection_input.snapshot_id}|{rev_clean}|"
                f"{bundle.docx_sha256}|{bundle.pdf_sha256}|{bundle.xlsx_sha256}".encode("utf-8")
            ).hexdigest()
        )
        is_wall1_unpriced = (
            projection_input.envelope_mode
            is ProposalEnvelopeMode.TECHNICAL_ONLY_UNPRICED
        )

        if not gate_report.is_issuable:
            quarantined_record = PersistedProposalRenderRecord(
                render_id=uuid4(),
                tenant_id=projection_input.tenant_id,
                quote_case_uuid=projection_input.quote_case_uuid,
                snapshot_id=projection_input.snapshot_id,
                revision_label=rev_clean,
                quote_reference_no=bundle.quote_reference_no,
                envelope_mode=projection_input.envelope_mode,
                channel_binding_code=bundle.channel_binding_code,
                template_pack_sha256=bundle.template_pack_sha256,
                render_status="QUARANTINED_POST_RENDER_GATE_FAILED",
                docx_worm_blob_uri=None,
                docx_sha256=bundle.docx_sha256,
                pdf_worm_blob_uri=None,
                pdf_sha256=bundle.pdf_sha256,
                xlsx_worm_blob_uri=None,
                xlsx_sha256=bundle.xlsx_sha256,
                qap_annexure_worm_uri=None,
                regret_schedule_worm_uri=None,
                check_c8_verified=bundle.check_c8_verified,
                wall1_zero_price_verified=is_wall1_unpriced,
                release_gate_report_sha256=gate_report.report_sha256,
                worm_retain_until_utc=None,
                idempotency_key=eff_idem_key,
            )
            return quarantined_record, gate_report, ()

        retain_until_iso = _compute_worm_retain_until_iso(self._worm_retention_years)
        base_offer_prefix = f"{tid_lower}/offers/{case_lower}/{rev_clean}"

        docx_uri = await self._upload_and_worm_lock(
            tenant_id=projection_input.tenant_id,
            blob_name=f"{base_offer_prefix}/offer-{bundle.docx_sha256}.docx",
            content_bytes=bundle.docx_bytes,
            content_type=_DOCX_MEDIA_TYPE,
            retain_until_utc_iso=retain_until_iso,
        )
        pdf_uri = await self._upload_and_worm_lock(
            tenant_id=projection_input.tenant_id,
            blob_name=f"{base_offer_prefix}/offer-{bundle.pdf_sha256}.pdf",
            content_bytes=bundle.pdf_bytes,
            content_type=_PDF_MEDIA_TYPE,
            retain_until_utc_iso=retain_until_iso,
        )
        xlsx_uri = await self._upload_and_worm_lock(
            tenant_id=projection_input.tenant_id,
            blob_name=f"{base_offer_prefix}/schedule-{bundle.xlsx_sha256}.xlsx",
            content_bytes=bundle.xlsx_bytes,
            content_type=_XLSX_MEDIA_TYPE,
            retain_until_utc_iso=retain_until_iso,
        )

        qap_uri: str | None = None
        if (
            bundle.qap_annexure_docx_bytes is not None
            and bundle.qap_annexure_sha256 is not None
        ):
            qap_uri = await self._upload_and_worm_lock(
                tenant_id=projection_input.tenant_id,
                blob_name=f"{base_offer_prefix}/qap-{bundle.qap_annexure_sha256}.docx",
                content_bytes=bundle.qap_annexure_docx_bytes,
                content_type=_DOCX_MEDIA_TYPE,
                retain_until_utc_iso=retain_until_iso,
            )

        regret_uri: str | None = None
        if (
            bundle.regret_schedule_docx_bytes is not None
            and bundle.regret_schedule_sha256 is not None
        ):
            regret_uri = await self._upload_and_worm_lock(
                tenant_id=projection_input.tenant_id,
                blob_name=f"{base_offer_prefix}/regret-{bundle.regret_schedule_sha256}.docx",
                content_bytes=bundle.regret_schedule_docx_bytes,
                content_type=_DOCX_MEDIA_TYPE,
                retain_until_utc_iso=retain_until_iso,
            )

        render_record = PersistedProposalRenderRecord(
            render_id=uuid4(),
            tenant_id=projection_input.tenant_id,
            quote_case_uuid=projection_input.quote_case_uuid,
            snapshot_id=projection_input.snapshot_id,
            revision_label=rev_clean,
            quote_reference_no=bundle.quote_reference_no,
            envelope_mode=projection_input.envelope_mode,
            channel_binding_code=bundle.channel_binding_code,
            template_pack_sha256=bundle.template_pack_sha256,
            render_status="RENDERED_AND_WORM_LOCKED",
            docx_worm_blob_uri=docx_uri,
            docx_sha256=bundle.docx_sha256,
            pdf_worm_blob_uri=pdf_uri,
            pdf_sha256=bundle.pdf_sha256,
            xlsx_worm_blob_uri=xlsx_uri,
            xlsx_sha256=bundle.xlsx_sha256,
            qap_annexure_worm_uri=qap_uri,
            regret_schedule_worm_uri=regret_uri,
            check_c8_verified=bundle.check_c8_verified,
            wall1_zero_price_verified=is_wall1_unpriced,
            release_gate_report_sha256=gate_report.report_sha256,
            worm_retain_until_utc=retain_until_iso,
            idempotency_key=eff_idem_key,
        )
        persisted_record = await self._issuance_repo.upsert_rendered_proposal_record(
            render_record,
            gate_report,
        )

        # Render & WORM-lock all associated buyer portal turnaround schedules (038:115, 038:131 exact URIs)
        turnaround_fill_ids: list[UUID] = []
        for req in turnaround_requests:
            writer = self._turnaround_writers.get(req.format_kind)
            if writer is None:
                raise KeyError(
                    f"NO_TURNAROUND_WRITER_REGISTERED_FOR_FORMAT:{req.format_kind.value}"
                )
            fill_receipt = await asyncio.to_thread(
                writer.populate_turnaround_artifact,
                tenant_id=projection_input.tenant_id,
                format_kind=req.format_kind,
                source_artifact_id=req.source_artifact_id,
                airlock_disposition=req.airlock_disposition,
                post_ocr_state=req.post_ocr_state,
                source_sanitized_blob_uri=req.source_sanitized_blob_uri,
                redacted_projection_blob_uri=req.redacted_projection_blob_uri,
                source_bytes=req.source_bytes,
                source_encoding=req.source_encoding,
                cell_writes=req.cell_writes,
                commercial_remark_placeholder=req.commercial_remark_placeholder,
                locked_header_regexes=req.locked_header_regexes,
                expected_tag_labels=req.expected_tag_labels,
                pricing_in_scope=req.pricing_in_scope,
                deviation_round_column_header_regexes=req.deviation_round_column_header_regexes,
                required_deviation_ids=req.required_deviation_ids,
            )
            file_ext = (
                "csv"
                if req.format_kind is PortalTurnaroundFormatKind.DELIMITED_SCHEDULE_CSV
                else "xlsx"
            )
            turnaround_blob_name = (
                f"{base_offer_prefix}/turnarounds/{fill_receipt.output_sha256}.{file_ext}"
            )
            turnaround_worm_uri = await self._upload_and_worm_lock(
                tenant_id=projection_input.tenant_id,
                blob_name=turnaround_blob_name,
                content_bytes=fill_receipt.output_bytes,
                content_type=fill_receipt.output_media_type,
                retain_until_utc_iso=retain_until_iso,
            )

            # 038:125-134 overflow protection: compress audit log to zstandard blob when > 65,536 B
            audit_json_bytes = json.dumps(
                [list(entry) for entry in fill_receipt.cell_audit_entries],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            overflow_uri: str | None = None
            if len(audit_json_bytes) > CELL_AUDIT_INLINE_MAX_BYTES:
                zst_bytes = zstd.ZstdCompressor(level=3).compress(audit_json_bytes)
                zst_sha = hashlib.sha256(zst_bytes).hexdigest()
                overflow_blob_name = f"{base_offer_prefix}/turnarounds/{zst_sha}.json.zst"
                overflow_uri = await self._upload_and_worm_lock(
                    tenant_id=projection_input.tenant_id,
                    blob_name=overflow_blob_name,
                    content_bytes=zst_bytes,
                    content_type=_ZSTD_JSON_MEDIA_TYPE,
                    retain_until_utc_iso=retain_until_iso,
                )

            fill_id = await self._issuance_repo.record_portal_turnaround_fill(
                tenant_id=projection_input.tenant_id,
                render_id=persisted_record.render_id,
                receipt=fill_receipt,
                output_worm_blob_uri=turnaround_worm_uri,
                cell_audit_overflow_blob_uri=overflow_uri,
            )
            turnaround_fill_ids.append(fill_id)

        # Wall-2 Constitutional Invariant: ZERO external auto-send (email/SMTP/portal push) from worker!
        return persisted_record, gate_report, tuple(turnaround_fill_ids)


class RfiPackOutboxWorker:
    """Async outbox worker rendering Buyer RFI packs off-loop into draft or 7-year WORM containers (Wall-2 zero auto-send)."""

    def __init__(
        self,
        *,
        rfi_renderer: RfiClarificationPackRendererPort,
        blob_vault: CatalogBlobVaultPort,
        worm_retention_years: int = DEFAULT_WORM_RETENTION_YEARS,
    ) -> None:
        self._rfi_renderer = rfi_renderer
        self._blob_vault = blob_vault
        self._worm_retention_years = max(1, int(worm_retention_years))

    async def process_rfi_pack_render_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        rfi_pack_id: UUID,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
        issue_as_worm: bool = True,
        traceparent: str | None = None,
    ) -> RfiPackRenderReceipt:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_RFI_WORKER")

        otel_tok = _attach_otel_parent_context(traceparent)
        try:
            return await self._process_rfi_pack_render_attached_async(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                revision_label=revision_label,
                rfi_pack_id=rfi_pack_id,
                rfi_pack_seq=rfi_pack_seq,
                quote_reference_code=quote_reference_code,
                buyer_display_name=buyer_display_name,
                items=items,
                issue_as_worm=issue_as_worm,
            )
        finally:
            _detach_otel_parent_context(otel_tok)

    async def _process_rfi_pack_render_attached_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        rfi_pack_id: UUID,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
        issue_as_worm: bool = True,
    ) -> RfiPackRenderReceipt:

        rev_clean = _validate_revision_label(revision_label)
        retain_until_iso = (
            _compute_worm_retain_until_iso(self._worm_retention_years)
            if issue_as_worm
            else None
        )
        media_by_format: dict[RfiExportFormat, str] = {
            RfiExportFormat.DOCX: _DOCX_MEDIA_TYPE,
            RfiExportFormat.PDF: _PDF_MEDIA_TYPE,
            RfiExportFormat.XLSX: _XLSX_MEDIA_TYPE,
        }
        uris: dict[RfiExportFormat, str] = {}
        digests: dict[RfiExportFormat, str] = {}

        for fmt in (RfiExportFormat.DOCX, RfiExportFormat.PDF, RfiExportFormat.XLSX):
            rendered = await asyncio.to_thread(
                self._rfi_renderer.render_rfi_pack_bytes,
                rfi_pack_id=rfi_pack_id,
                rfi_pack_seq=rfi_pack_seq,
                quote_reference_code=quote_reference_code,
                buyer_display_name=buyer_display_name,
                items=items,
                export_format=fmt,
            )
            if issue_as_worm:
                container = DEMAND_WORM_OFFERS_CONTAINER
                blob_key = build_issued_rfi_worm_blob_key(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    revision_label=rev_clean,
                    rfi_pack_seq=rfi_pack_seq,
                    content_sha256=rendered.content_sha256,
                    export_format=fmt,
                )
            else:
                container = DEMAND_SANITIZED_CONTAINER
                blob_key = build_rfi_draft_blob_key(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    content_sha256=rendered.content_sha256,
                    export_format=fmt,
                )

            receipt = await self._blob_vault.put_claim_check_blob(
                container_name=container,
                content_bytes=rendered.content_bytes,
                content_type=media_by_format[fmt],
                blob_name_override=blob_key,
                tenant_id=tenant_id,
            )
            if issue_as_worm and retain_until_iso is not None:
                await self._blob_vault.arm_epoch_worm_lock(
                    container_name=container,
                    blob_name=receipt.blob_name,
                    version_id=receipt.version_id,
                    retain_until_utc_iso=retain_until_iso,
                )
            uris[fmt] = receipt.claim_check_uri
            digests[fmt] = rendered.content_sha256

        return RfiPackRenderReceipt(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=rev_clean,
            rfi_pack_id=rfi_pack_id,
            rfi_pack_seq=rfi_pack_seq,
            is_issued_worm=issue_as_worm,
            docx_blob_uri=uris[RfiExportFormat.DOCX],
            docx_sha256=digests[RfiExportFormat.DOCX],
            pdf_blob_uri=uris[RfiExportFormat.PDF],
            pdf_sha256=digests[RfiExportFormat.PDF],
            xlsx_blob_uri=uris[RfiExportFormat.XLSX],
            xlsx_sha256=digests[RfiExportFormat.XLSX],
            worm_retain_until_utc=retain_until_iso,
            auto_sent_to_buyer=False,
        )


@dataclass(frozen=True, slots=True)
class DemandRfqWorkerDrainReport:
    """Summary returned after one cooperative drain pass of `DemandRfqWorkerRunner`."""

    worker_id: str
    workload_role: PgPoolWorkloadRole
    claimed_jobs_count: int
    completed_jobs_count: int
    failed_jobs_count: int
    claimed_outbox_count: int
    processed_outbox_count: int
    failed_outbox_count: int
    preempted_early: bool


_WORKER_SERVICE_OID: UUID = UUID("00000000-0000-4000-8000-000000000077")


def _parse_blob_uri_pair(uri: str, default_container: str) -> tuple[str, str]:
    cleaned = (uri or "").strip()
    if cleaned.startswith("blob://"):
        rest = cleaned[len("blob://") :]
        if "/" in rest:
            c_name, b_key = rest.split("/", 1)
            return c_name, b_key
    return default_container, cleaned.lstrip("/")


class LiveDemandRfqJobDispatcher(DemandRfqJobDispatcherPort):
    """Concrete driving-layer dispatcher wiring `039 demand_rfq_jobs` to `ExecuteCopilotTurnUseCase` (`Claim E`)."""

    def __init__(
        self,
        *,
        queue_adapter: Any,
        turn_executor: ExecuteCopilotTurnUseCase,
        case_repository: Any,
        cartridge_hydrator: Any | None = None,
    ) -> None:
        self._queue = queue_adapter
        self._turn_executor = turn_executor
        self._case_repo = case_repository
        self._cartridge_hydrator = cartridge_hydrator

    async def list_active_tenant_ids(self) -> tuple[UUID, ...]:
        return tuple(await self._queue.list_active_tenant_ids())

    async def claim_next_demand_job_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        job_kinds: tuple[str, ...] = (),
    ) -> DemandRfqJobRecord | None:
        row = await self._queue.claim_next_demand_job_row_async(
            tenant_id=tenant_id,
            worker_id=worker_id,
            job_kinds=job_kinds,
        )
        if row is None:
            return None
        return DemandRfqJobRecord(
            job_id=row["job_id"],
            tenant_id=row["tenant_id"],
            quote_case_uuid=row["quote_case_uuid"],
            revision_label=row["revision_label"],
            preemption_epoch=row["preemption_epoch"],
            job_kind=row["job_kind"],
            lease_token=row["lease_token"],
            traceparent=row.get("traceparent"),
        )

    async def dispatch_demand_job_async(
        self,
        *,
        job: DemandRfqJobRecord,
    ) -> str:
        with bind_tenant_execution_context(
            job.tenant_id,
            traceparent=job.traceparent or "",
        ):
            try:
                if self._cartridge_hydrator is not None:
                    hydrate_fn = getattr(self._cartridge_hydrator, "hydrate_tenant_epoch_async", None)
                    if callable(hydrate_fn):
                        try:
                            await hydrate_fn(job.tenant_id)
                        except LookupError:
                            pass

                tid_vo = TenantId(job.tenant_id)
                snap = await self._case_repo.load_case_for_turn_async(
                    tenant_id=tid_vo,
                    quote_case_uuid=job.quote_case_uuid,
                    revision_label=job.revision_label,
                )
                if snap is None:
                    await self._queue.fail_demand_job_row_async(
                        tenant_id=job.tenant_id,
                        job_id=job.job_id,
                        quote_case_uuid=job.quote_case_uuid,
                        revision_label=job.revision_label,
                        lease_token=job.lease_token,
                        error_code=f"QUOTE_CASE_REVISION_NOT_FOUND:{job.quote_case_uuid}:{job.revision_label}",
                    )
                    return "FAILED"

                if int(job.preemption_epoch) < int(snap.preemption_epoch):
                    await self._queue.complete_demand_job_row_async(
                        tenant_id=job.tenant_id,
                        job_id=job.job_id,
                        quote_case_uuid=job.quote_case_uuid,
                        revision_label=job.revision_label,
                        lease_token=job.lease_token,
                        event_code="JOB_SUPERSEDED_PRE_TURN_ZERO_BURN",
                        result_summary={
                            "status": "SUPERSEDED",
                            "job_preemption_epoch": int(job.preemption_epoch),
                            "server_preemption_epoch": int(snap.preemption_epoch),
                        },
                    )
                    return "COMPLETED"

                service_principal = AuthenticatedPrincipal(
                    tenant_id=job.tenant_id,
                    entra_tid=job.tenant_id,
                    entra_oid=_WORKER_SERVICE_OID,
                    display_name="Demand RFQ Background Worker",
                    upn_snapshot="demand-rfq-worker@system.local",
                    granted_roles=frozenset({SystemRole.QUOTATION_ENGINEER}),
                    effective_roles=frozenset({SystemRole.QUOTATION_ENGINEER}),
                    token_uti=f"worker-job-{job.job_id}",
                    auth_age_seconds=0,
                    principal_kind=PrincipalKind.SYSTEM_WORKER,
                )
                turn_cmd = CopilotTurnExecutionCommand(
                    quote_case_uuid=job.quote_case_uuid,
                    revision_label=job.revision_label,
                    expected_v_live=snap.v_live,
                    expected_turn_seq=snap.turn_seq,
                    lease_token=max(1, int(job.lease_token)),
                    idempotency_key=f"worker:{job.job_id}:{job.lease_token}",
                )
                receipt = await self._turn_executor.run_copilot_turn_async(
                    principal=service_principal,
                    command=turn_cmd,
                )
                await self._queue.complete_demand_job_row_async(
                    tenant_id=job.tenant_id,
                    job_id=job.job_id,
                    quote_case_uuid=job.quote_case_uuid,
                    revision_label=job.revision_label,
                    lease_token=job.lease_token,
                    event_code="JOB_COMPLETED",
                    result_summary={
                        "job_kind": job.job_kind,
                        "committed_turn_seq": int(receipt.committed_turn_seq),
                        "turn_status": receipt.turn_status.value,
                    },
                )
                return "COMPLETED"
            except Exception as exc:
                await self._queue.fail_demand_job_row_async(
                    tenant_id=job.tenant_id,
                    job_id=job.job_id,
                    quote_case_uuid=job.quote_case_uuid,
                    revision_label=job.revision_label,
                    lease_token=job.lease_token,
                    error_code=f"{type(exc).__name__}:{exc}",
                )
                raise


class LiveDemandOutboxConsumer(DemandOutboxConsumerPort):
    """Concrete driving-layer consumer over `040 demand_transactional_outbox` (`Claim E`)."""

    def __init__(self, *, queue_adapter: Any) -> None:
        self._queue = queue_adapter

    async def claim_next_outbox_event_async(
        self,
        *,
        tenant_id: UUID,
        worker_id: str,
        event_types: tuple[str, ...] = (),
    ) -> DemandOutboxEventRecord | None:
        row = await self._queue.claim_next_demand_outbox_row_async(
            tenant_id=tenant_id,
            worker_id=worker_id,
            event_types=event_types,
        )
        if row is None:
            return None
        return DemandOutboxEventRecord(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            quote_case_uuid=row["quote_case_uuid"],
            revision_label=row["revision_label"],
            event_type=row["event_type"],
            event_idempotency_key=row["event_idempotency_key"],
            lease_token=row["lease_token"],
            payload_json=row["payload_json"],
        )

    async def mark_outbox_event_processed_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
    ) -> None:
        await self._queue.mark_demand_outbox_row_processed_async(
            tenant_id=tenant_id,
            event_id=event_id,
            lease_token=lease_token,
        )

    async def record_outbox_event_failure_async(
        self,
        *,
        tenant_id: UUID,
        event_id: UUID,
        lease_token: int,
        error_code: str,
    ) -> None:
        await self._queue.record_demand_outbox_row_failure_async(
            tenant_id=tenant_id,
            event_id=event_id,
            lease_token=lease_token,
            error_code=error_code,
        )


def build_live_demand_outbox_event_handler(
    *,
    proposal_worker: ProposalIssuanceOutboxWorker,
    rfi_worker: RfiPackOutboxWorker,
    blob_vault: CatalogBlobVaultPort,
    release_context_port: IssuanceReleaseContextReadPort | None = None,
    worm_retention_years: int = DEFAULT_WORM_RETENTION_YEARS,
) -> Callable[[DemandOutboxEventRecord], Awaitable[None]]:
    """Builds the live outbox handler (`Option A` zstd WORM upload + DOCX/PDF/XLSX & RFI rendering)."""

    async def _handle_event(evt: DemandOutboxEventRecord) -> None:
        payload = json.loads(evt.payload_json) if evt.payload_json.strip() else {}
        if evt.event_type == "PROPOSAL_BUNDLE_RENDER_REQUESTED":
            snapshot_id = UUID(str(payload.get("snapshot_id") or evt.event_id))
            quote_ref_no = str(payload.get("quote_reference_no") or f"{evt.quote_case_uuid}-{evt.revision_label}")
            channel_code = str(payload.get("channel_binding_code") or "DIRECT_DOMESTIC")
            tpl_sha = str(payload.get("template_pack_sha256") or ("0" * 64))
            staged_uri = payload.get("staged_lifted_envelope_blob_uri")
            target_worm_uri = str(payload.get("lifted_envelope_claim_blob_uri") or "")
            lifted_sha = str(payload.get("lifted_envelope_sha256") or "")

            canonical_json_text = "{}"
            if staged_uri:
                sc, sk = _parse_blob_uri_pair(str(staged_uri), DEMAND_SANITIZED_CONTAINER)
                staged_bytes = await blob_vault.get_claim_check_bytes(
                    container_name=sc,
                    blob_name=sk,
                    tenant_id=evt.tenant_id,
                )
                if staged_bytes[:4] == b"\x28\xb5\x2f\xfd":
                    zst_bytes = staged_bytes
                    canonical_bytes = zstd.ZstdDecompressor().decompress(staged_bytes)
                else:
                    canonical_bytes = staged_bytes
                    zst_bytes = zstd.ZstdCompressor(level=3).compress(staged_bytes)
                canonical_json_text = canonical_bytes.decode("utf-8")
                if not lifted_sha:
                    lifted_sha = hashlib.sha256(canonical_bytes).hexdigest()
                if target_worm_uri:
                    _wc, target_key = _parse_blob_uri_pair(target_worm_uri, DEMAND_WORM_OFFERS_CONTAINER)
                else:
                    target_key = build_lifted_envelope_worm_blob_key(
                        tenant_id=evt.tenant_id,
                        quote_case_uuid=evt.quote_case_uuid,
                        revision_label=evt.revision_label,
                        envelope_sha256=lifted_sha,
                    )
                retain_until = _compute_worm_retain_until_iso(worm_retention_years)
                worm_rcpt = await blob_vault.put_claim_check_blob(
                    container_name=DEMAND_WORM_OFFERS_CONTAINER,
                    content_bytes=zst_bytes,
                    content_type=_ZSTD_JSON_MEDIA_TYPE,
                    blob_name_override=target_key,
                    tenant_id=evt.tenant_id,
                )
                await blob_vault.arm_epoch_worm_lock(
                    container_name=DEMAND_WORM_OFFERS_CONTAINER,
                    blob_name=worm_rcpt.blob_name,
                    version_id=worm_rcpt.version_id,
                    retain_until_utc_iso=retain_until,
                )

            kyc = _default_kyc_profile()
            tax = _default_tax_regime()
            warranties = _default_warranty_selections(frozenset({"IN_HOUSE_CATALOG"}))
            suppress_footer = False
            if release_context_port is not None:
                rel_ctx = await release_context_port.load_issuance_release_context_ro_async(
                    tenant_id=TenantId(evt.tenant_id),
                    quote_case_uuid=evt.quote_case_uuid,
                    revision_label=evt.revision_label,
                )
                if rel_ctx.kyc_profile is not None:
                    kyc = rel_ctx.kyc_profile
                if rel_ctx.tax_regime is not None:
                    tax = rel_ctx.tax_regime
                warranties = rel_ctx.warranty_selections or _default_warranty_selections(
                    rel_ctx.line_scope_dispositions
                )
                suppress_footer = rel_ctx.suppress_local_agent_footer

            parsed_env = json.loads(canonical_json_text) if canonical_json_text.strip() else {}
            deviations = tuple(
                BilateralDeviationEntry(
                    deviation_id=str(d.get("deviation_id") or f"DEV-{idx:02d}"),
                    source_origin=str(d.get("source_origin") or "ENGINEER_OVERRIDE"),
                    buyer_clause_reference=str(d.get("buyer_clause_reference") or "GENERAL"),
                    offered_deviation_statement=str(d.get("offered_deviation_statement") or ""),
                    technical_justification=str(d.get("technical_justification") or "Verified during issuance."),
                )
                for idx, d in enumerate(parsed_env.get("deviations") or (), start=1)
                if isinstance(d, dict) and str(d.get("offered_deviation_statement") or "").strip()
            )
            channel_binding = ResolvedChannelStationeryBinding(
                tenant_id=evt.tenant_id,
                canonical_channel_code=channel_code,
                template_pack_binding_code=tpl_sha[:16],
                band_b_theme_sha256=tpl_sha,
                required_whitelist_scope_tag=None,
                excluded_scope_tags=frozenset(),
                default_unqualified_ex_jurisdiction=kyc.home_country_iso2,
                auto_promote_boiler_jurisdiction=None,
                partner_rebrand_prefix_pairs=(),
            )
            proj_input = ProposalProjectionInput(
                tenant_id=evt.tenant_id,
                quote_case_uuid=evt.quote_case_uuid,
                snapshot_id=snapshot_id,
                quote_reference_no=quote_ref_no,
                revision_label=evt.revision_label,
                form_number="FRM-TECH-01",
                envelope_mode=ProposalEnvelopeMode.TECHNICAL_ONLY_UNPRICED,
                channel_binding=channel_binding,
                kyc_profile=kyc,
                warranty_selections=warranties,
                tax_regime=tax,
                deviations=deviations,
                suppress_local_agent_footer=suppress_footer,
                snapshot_payload_json=canonical_json_text,
            )
            await proposal_worker.process_proposal_render_outbox_event_async(
                projection_input=proj_input,
                idempotency_key=evt.event_idempotency_key,
                traceparent=evt.traceparent,
            )
            return

        if evt.event_type == "RFI_PACK_RENDER_REQUESTED":
            rfi_items = tuple(
                ConsolidatedRfiQuestionItem(
                    rfi_code=str(it.get("rfi_code") or f"RFI-{idx:02d}"),
                    question_text=str(it.get("question_text") or ""),
                    affected_tag_numbers=tuple(str(t) for t in (it.get("affected_tag_numbers") or ())),
                    blocking_severity=str(it.get("blocking_severity") or "HIGH"),
                )
                for idx, it in enumerate(payload.get("items") or (), start=1)
                if isinstance(it, dict) and str(it.get("question_text") or "").strip()
            )
            if rfi_items:
                await rfi_worker.process_rfi_pack_render_async(
                    tenant_id=evt.tenant_id,
                    quote_case_uuid=evt.quote_case_uuid,
                    revision_label=evt.revision_label,
                    rfi_pack_id=UUID(str(payload.get("rfi_pack_id") or evt.event_id)),
                    rfi_pack_seq=max(1, int(payload.get("rfi_pack_seq") or 1)),
                    quote_reference_code=str(
                        payload.get("quote_reference_code") or f"{evt.quote_case_uuid}-{evt.revision_label}"
                    ),
                    buyer_display_name=str(payload.get("buyer_display_name") or "Buyer"),
                    items=rfi_items,
                    issue_as_worm=bool(payload.get("issue_as_worm", False)),
                )
            return

    return _handle_event


@dataclass(frozen=True, slots=True)
class DemandRfqWorkerRuntime:
    """Composition-root injected runtime bundle for `demand_rfq_worker` (`0` driven imports here)."""

    job_dispatcher: DemandRfqJobDispatcherPort | None = None
    outbox_consumer: DemandOutboxConsumerPort | None = None
    outbox_event_handler: Callable[[DemandOutboxEventRecord], Awaitable[None]] | None = None
    otel_provider: Any = None
    aclose_hook: Callable[[], Awaitable[None]] | None = None

    async def aclose(self) -> None:
        if self.aclose_hook is not None:
            await self.aclose_hook()


DemandRfqWorkerRuntimeFactory = Callable[[str, str], Awaitable[DemandRfqWorkerRuntime]]
_REGISTERED_RUNTIME_FACTORY: DemandRfqWorkerRuntimeFactory | None = None


def register_demand_rfq_worker_runtime_factory(
    factory: DemandRfqWorkerRuntimeFactory | None,
) -> None:
    """Registers the composition-root runtime factory (wired by S6 `container.py`)."""
    global _REGISTERED_RUNTIME_FACTORY
    _REGISTERED_RUNTIME_FACTORY = factory


def _extract_otel_parent_context(w3c_traceparent: str) -> Any:
    from src.bootstrap.container import extract_otel_job_parent_context

    return extract_otel_job_parent_context(w3c_traceparent)


def _flush_worker_otel(otel_provider: Any) -> bool:
    from src.bootstrap.container import flush_worker_otel

    return flush_worker_otel(otel_provider)


class DemandRfqWorkerRunner:
    """Cooperative drain runner for Demand RFQ jobs (`039`) and transactional outbox (`040`)."""

    def __init__(
        self,
        *,
        job_dispatcher: DemandRfqJobDispatcherPort | None = None,
        outbox_consumer: DemandOutboxConsumerPort | None = None,
        outbox_event_handler: Callable[[DemandOutboxEventRecord], Awaitable[None]] | None = None,
        worker_id: str | None = None,
        preemption_trap: PreemptionSignalTrap | None = None,
    ) -> None:
        self._job_dispatcher = job_dispatcher
        self._outbox_consumer = outbox_consumer
        self._outbox_event_handler = outbox_event_handler
        self._worker_id = (
            worker_id or f"demand-rfq-{socket.gethostname()}-{os.getpid()}"
        )
        self._preemption_trap = preemption_trap

    async def drain_once_async(
        self,
        *,
        tenant_ids: tuple[UUID, ...] = (),
        max_jobs: int = 200,
        job_kinds: tuple[str, ...] = (),
        outbox_event_types: tuple[str, ...] = (),
    ) -> DemandRfqWorkerDrainReport:
        eff_tids = tenant_ids
        if not eff_tids and self._job_dispatcher is not None:
            eff_tids = tuple(await self._job_dispatcher.list_active_tenant_ids())

        claimed_jobs = 0
        completed_jobs = 0
        failed_jobs = 0
        claimed_outbox = 0
        processed_outbox = 0
        failed_outbox = 0
        preempted = False
        cap = max(1, int(max_jobs))

        from collections import deque

        def _bind_worker_trace_ctx(tenant_id: UUID, raw_tp: str | None, action_id: str) -> object:
            parsed = parse_w3c_traceparent(raw_tp)
            if parsed is not None:
                tid_hex, parent_sid, sampled = parsed
            else:
                tid_hex, parent_sid, sampled = mint_random_trace_id(), None, True
            span_id = mint_random_span_id()
            ctx = TracePropagationContext(
                w3c_traceparent=format_w3c_traceparent(tid_hex, span_id, sampled=sampled),
                w3c_trace_id=tid_hex,
                w3c_span_id=span_id,
                parent_span_id=parent_sid,
                ui_action_id=action_id,
                tenant_id=tenant_id,
            )
            return bind_active_trace_context(ctx)

        tenant_ring: deque[UUID] = deque(eff_tids)
        while tenant_ring and (claimed_jobs + claimed_outbox) < cap:
            if self._preemption_trap is not None and self._preemption_trap.preempt_requested:
                preempted = True
                break
            tid = tenant_ring.popleft()
            made_progress = False

            if self._job_dispatcher is not None and (claimed_jobs + claimed_outbox) < cap:
                job = await self._job_dispatcher.claim_next_demand_job_async(
                    tenant_id=tid,
                    worker_id=self._worker_id,
                    job_kinds=job_kinds,
                )
                if job is not None:
                    made_progress = True
                    claimed_jobs += 1
                    trace_tok = _bind_worker_trace_ctx(tid, job.traceparent, "worker.demand_job")
                    otel_tok = None
                    if job.traceparent and (
                        "opentelemetry" in sys.modules
                        or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
                    ):
                        otel_ctx = _extract_otel_parent_context(job.traceparent)
                        if otel_ctx is not None:
                            try:
                                from opentelemetry import context as otel_context

                                otel_tok = otel_context.attach(otel_ctx)
                            except Exception:
                                otel_tok = None
                    try:
                        status = await self._job_dispatcher.dispatch_demand_job_async(job=job)
                        if str(status).upper() in ("COMPLETED", "SUCCEEDED", "OK"):
                            completed_jobs += 1
                        else:
                            failed_jobs += 1
                    except Exception:
                        failed_jobs += 1
                    finally:
                        reset_active_trace_context(trace_tok)  # type: ignore[arg-type]
                        if otel_tok is not None:
                            try:
                                from opentelemetry import context as otel_context

                                otel_context.detach(otel_tok)
                            except Exception:
                                pass

            if self._preemption_trap is not None and self._preemption_trap.preempt_requested:
                preempted = True
                break

            if (
                self._outbox_consumer is not None
                and self._outbox_event_handler is not None
                and (claimed_jobs + claimed_outbox) < cap
            ):
                evt = await self._outbox_consumer.claim_next_outbox_event_async(
                    tenant_id=tid,
                    worker_id=self._worker_id,
                    event_types=outbox_event_types,
                )
                if evt is not None:
                    made_progress = True
                    claimed_outbox += 1
                    trace_tok = _bind_worker_trace_ctx(tid, evt.traceparent, "worker.demand_outbox")
                    otel_tok = None
                    if evt.traceparent and (
                        "opentelemetry" in sys.modules
                        or os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
                    ):
                        otel_ctx = _extract_otel_parent_context(evt.traceparent)
                        if otel_ctx is not None:
                            try:
                                from opentelemetry import context as otel_context

                                otel_tok = otel_context.attach(otel_ctx)
                            except Exception:
                                otel_tok = None
                    try:
                        await self._outbox_event_handler(evt)
                        await self._outbox_consumer.mark_outbox_event_processed_async(
                            tenant_id=tid,
                            event_id=evt.event_id,
                            lease_token=evt.lease_token,
                        )
                        processed_outbox += 1
                    except Exception as exc:
                        failed_outbox += 1
                        await self._outbox_consumer.record_outbox_event_failure_async(
                            tenant_id=tid,
                            event_id=evt.event_id,
                            lease_token=evt.lease_token,
                            error_code=f"{type(exc).__name__}:{exc}",
                        )
                    finally:
                        reset_active_trace_context(trace_tok)  # type: ignore[arg-type]
                        if otel_tok is not None:
                            try:
                                from opentelemetry import context as otel_context

                                otel_context.detach(otel_tok)
                            except Exception:
                                pass

            if made_progress:
                tenant_ring.append(tid)

        return DemandRfqWorkerDrainReport(
            worker_id=self._worker_id,
            workload_role=WORKLOAD_ROLE,
            claimed_jobs_count=claimed_jobs,
            completed_jobs_count=completed_jobs,
            failed_jobs_count=failed_jobs,
            claimed_outbox_count=claimed_outbox,
            processed_outbox_count=processed_outbox,
            failed_outbox_count=failed_outbox,
            preempted_early=preempted,
        )


async def drain_demand_rfq_jobs_once(
    *,
    job_dispatcher: DemandRfqJobDispatcherPort | None = None,
    outbox_consumer: DemandOutboxConsumerPort | None = None,
    outbox_event_handler: Callable[[DemandOutboxEventRecord], Awaitable[None]] | None = None,
    tenant_ids: tuple[UUID, ...] = (),
    max_jobs: int = 200,
    job_kinds: tuple[str, ...] = (),
    outbox_event_types: tuple[str, ...] = (),
    worker_id: str | None = None,
    preemption_trap: PreemptionSignalTrap | None = None,
) -> DemandRfqWorkerDrainReport:
    """Convenience single-pass drain helper for CLI, KEDA jobs, and contract tests."""
    runner = DemandRfqWorkerRunner(
        job_dispatcher=job_dispatcher,
        outbox_consumer=outbox_consumer,
        outbox_event_handler=outbox_event_handler,
        worker_id=worker_id,
        preemption_trap=preemption_trap,
    )
    return await runner.drain_once_async(
        tenant_ids=tenant_ids,
        max_jobs=max_jobs,
        job_kinds=job_kinds,
        outbox_event_types=outbox_event_types,
    )


async def _run_demand_rfq_worker_cli_async(args: argparse.Namespace) -> int:
    otel_provider: Any = None
    runtime: DemandRfqWorkerRuntime | None = None
    try:
        app_env = os.getenv("APP_ENV", "").strip()
        validate_required_cloud_workload_env("demandRfqJob", os.environ, app_env=app_env)
        is_cloud = evaluate_is_cloud_environment(os.environ, app_env_override=app_env)
        dsn = os.getenv("DATABASE_POOL_DSN", "").strip()
        if not dsn:
            if is_cloud:
                raise RuntimeError(
                    "FATAL_CLOUD_CONFIG_MISSING: DATABASE_POOL_DSN is required for demandRfqJob in cloud runtime."
                )
            print(
                "[demand_rfq_worker] DATABASE_POOL_DSN is empty; exiting cleanly (0 work).",
                flush=True,
            )
            return 0

        if _REGISTERED_RUNTIME_FACTORY is None:
            try:
                from src.bootstrap.container import create_demand_rfq_worker_runtime
            except ImportError:
                create_demand_rfq_worker_runtime = None  # type: ignore[assignment]
            if create_demand_rfq_worker_runtime is not None:
                register_demand_rfq_worker_runtime_factory(create_demand_rfq_worker_runtime)

        if _REGISTERED_RUNTIME_FACTORY is None:
            if is_cloud:
                raise RuntimeError(
                    "FATAL_CLOUD_CONFIG_MISSING: demand_rfq_worker runtime factory is not registered."
                )
            print(
                "[demand_rfq_worker] No runtime factory registered; exiting cleanly (0 work).",
                flush=True,
            )
            return 0

        trap = PreemptionSignalTrap()
        trap.install_posix_handlers()
        runtime = await _REGISTERED_RUNTIME_FACTORY(dsn, app_env)
        otel_provider = runtime.otel_provider

        raw_tid = str(args.tenant_id or "").strip()
        explicit_tids: tuple[UUID, ...] = (UUID(raw_tid),) if raw_tid else ()
        raw_kind = str(args.job_kind or "").strip().upper()
        if raw_kind and raw_kind not in _SUPPORTED_JOB_KINDS:
            raise ValueError(
                f"UNSUPPORTED_DEMAND_JOB_KIND:{raw_kind!r}; supported={sorted(_SUPPORTED_JOB_KINDS)}"
            )
        job_kinds: tuple[str, ...] = (raw_kind,) if raw_kind else ()

        runner = DemandRfqWorkerRunner(
            job_dispatcher=runtime.job_dispatcher,
            outbox_consumer=runtime.outbox_consumer,
            outbox_event_handler=runtime.outbox_event_handler,
            preemption_trap=trap,
        )

        watch_sec = max(0, int(args.watch_interval_sec))
        while True:
            report = await runner.drain_once_async(
                tenant_ids=explicit_tids,
                max_jobs=int(args.max_jobs),
                job_kinds=job_kinds,
            )
            print(
                f"[demand_rfq_worker] role={report.workload_role.value} worker={report.worker_id} "
                f"jobs_claimed={report.claimed_jobs_count} jobs_ok={report.completed_jobs_count} "
                f"jobs_fail={report.failed_jobs_count} outbox_claimed={report.claimed_outbox_count} "
                f"outbox_ok={report.processed_outbox_count} outbox_fail={report.failed_outbox_count} "
                f"preempted={report.preempted_early}",
                flush=True,
            )
            if args.drain_and_exit or watch_sec <= 0 or trap.preempt_requested:
                break
            await asyncio.sleep(watch_sec)
        return 0
    finally:
        if runtime is not None or otel_provider is not None:
            _flush_worker_otel(otel_provider)
        if runtime is not None:
            await runtime.aclose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scale-to-Zero Demand RFQ, Proposal Issuance & Buyer RFI Outbox Worker."
    )
    parser.add_argument(
        "--tenant-id",
        default=os.getenv("DEMAND_WORKER_TARGET_TENANT_ID", ""),
        help="Optional explicit target tenant UUID filter.",
    )
    parser.add_argument(
        "--drain-and-exit",
        action="store_true",
        help="Drain all runnable Demand jobs & outbox events once, flush OTel, and exit 0.",
    )
    parser.add_argument(
        "--watch-interval-sec",
        type=int,
        default=3,
        help="Polling interval in whole seconds when not using --drain-and-exit (default: 3).",
    )
    parser.add_argument(
        "--max-jobs",
        type=int,
        default=200,
        help="Maximum jobs + outbox events to claim per pass (default: 200).",
    )
    parser.add_argument(
        "--job-kind",
        default="",
        help="Optional job_kind filter (PACKET_AIRLOCK_AND_LIFT, COPILOT_SYNTHESIS_TURN, PROPOSAL_OUTBOX_RENDER, RFI_PACK_RENDER).",
    )
    parsed = parser.parse_args(argv)
    return asyncio.run(_run_demand_rfq_worker_cli_async(parsed))


__all__: tuple[str, ...] = (
    "CELL_AUDIT_INLINE_MAX_BYTES",
    "DEFAULT_WORM_RETENTION_YEARS",
    "DEMAND_SANITIZED_CONTAINER",
    "DemandOutboxConsumerPort",
    "DemandOutboxEventRecord",
    "DemandRfqJobDispatcherPort",
    "DemandRfqJobRecord",
    "DemandRfqWorkerDrainReport",
    "DemandRfqWorkerRunner",
    "DemandRfqWorkerRuntime",
    "LiveDemandOutboxConsumer",
    "LiveDemandRfqJobDispatcher",
    "ProposalIssuanceOutboxWorker",
    "RfiPackOutboxWorker",
    "RfiPackRenderReceipt",
    "TurnaroundArtifactRenderRequest",
    "WORKLOAD_ROLE",
    "build_live_demand_outbox_event_handler",
    "drain_demand_rfq_jobs_once",
    "main",
    "register_demand_rfq_worker_runtime_factory",
)

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
